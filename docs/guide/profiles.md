# Profiles and releases

The same repository usually ships to more than one place: your laptop,
staging, production, maybe one customer who's still on Postgres 15. The code
is the same; a handful of values change. Those values are **properties**, and
a **profile** is a named set of them.

## Properties first

Anything you'd change between releases, put in a property and use it with
`${...}` (or `{{ ... }}` in Jinja templates):

```toml
# root pyproject.toml: defaults for every package
[tool.dockwriter.workspace]
properties = { postgres_version = "16", redis_version = "7", worker_replicas = "1", env = "dev" }
```

```toml
# deploy/dockwriter.toml
[dockwriter.compose.services.db]
image = "postgres:${postgres_version}"

[dockwriter.compose.services.redis]
image = "redis:${redis_version}-alpine"
```

## Profiles

```toml
[tool.dockwriter.workspace.profiles.staging]
properties = { env = "staging", postgres_version = "17" }

[tool.dockwriter.workspace.profiles.prod]
properties = { env = "prod", postgres_version = "17.2", redis_version = "8", worker_replicas = "3" }
skip = ["python.typecheck"]     # profiles can skip steps too
```

```bash
dockwriter build --all                # postgres:16, redis:7
dockwriter publish --all -P prod      # postgres:17.2, redis:8, 3 workers
dockwriter build -P prod -P eu        # several profiles: later ones win
DOCKWRITER_PROFILES=prod dockwriter publish --all    # from CI variables
```

- At the workspace root (`[tool.dockwriter.workspace.profiles.<name>]`) a
  profile applies to every package. A package can define its own
  `[tool.dockwriter.profiles.<name>]`; for the same key, the package's wins.
- A profile that nothing defines is an error, so a typo doesn't silently ship
  the defaults.
- `${profiles}` holds the active profile names (`prod,eu`), handy in
  templates and hooks.

## One-off changes

`--set` beats everything, profiles included:

```bash
dockwriter build -p deploy -P prod --set postgres_version=18
```

Environment variables work too: `DOCKWRITER_VAR_POSTGRES_VERSION=18`.

## Where did a value come from?

```bash
dockwriter properties -p deploy -P prod 'postgres*' env
```

```text
env              = prod  (profile)
postgres_version = 17.2  (profile)
```

The order, from lowest to highest priority: info (project, git, build) →
images of earlier packages → workspace `properties` → the package's
`properties` → active profiles → `DOCKWRITER_VAR_*` → `--set`.

## Services you don't build

Postgres, Redis, a message broker: anything in the compose file that isn't one
of your packages. Give it an `image` that uses a property, either in TOML:

```toml
[dockwriter.compose.services.db]
image = "postgres:${postgres_version}"
environment = { POSTGRES_PASSWORD = "${POSTGRES_PASSWORD:?}" }
```

or in your compose template (`source = "compose.yaml.j2"`):

```yaml
db:
  image: postgres:{{ postgres_version }}
```

`${POSTGRES_PASSWORD:?}` isn't a dockwriter property, so it's left in the
file for `docker compose` to fill in when the stack starts. Keep secrets that
way, out of the generated files.

See the [full-stack example](../examples.md#full-stack) for all of this
together.
