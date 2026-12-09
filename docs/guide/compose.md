# Docker Compose

dockwriter writes a `compose.yaml` that runs the images of the build. It only
writes the file; you run it with `docker compose -f target/compose.yaml up`.

```toml
[tool.dockwriter.compose]
enabled = true
```

With nothing else set, the file has one service for this package's image and
one for each `depends_on` package that builds an image, with `depends_on`
between them. In a monorepo, give the stack its own package:

```toml
# deploy/pyproject.toml (or dockwriter.toml)
[tool.dockwriter]
depends_on = ["api", "worker"]

[tool.dockwriter.compose]
enabled = true

[tool.dockwriter.compose.services.api]   # merged into the generated service
ports = ["8000:8000"]
environment = { VERSION = "${project.version}", DB_URL = "${DB_URL}" }
depends_on = ["db"]

[tool.dockwriter.compose.services.db]    # any other service
image = "postgres:17"
```

```yaml
# target/compose.yaml after `dockwriter build --all`
name: deploy
services:
  api:
    image: ghcr.io/acme/api:1.4.0
    ports: ["8000:8000"]
    environment: {VERSION: 1.4.0, DB_URL: "${DB_URL}"}
    depends_on: [db]
  worker:
    image: ghcr.io/acme/worker:1.4.0
    depends_on: [api]
  db:
    image: postgres:17
```

Or start from your own compose file with `source = "compose.yaml"` (or
`compose.yaml.j2`, rendered with Jinja first). Everything else in the file is
kept. There are two ways to get the images of the build into it.

### Let dockwriter fill in `image:`

Services named like a package, listed in `packages = { web = "api" }`, or
marked with `x-dockwriter-package: api` get that package's image, and their
`build:` is removed:

```yaml
# compose.yaml
services:
  web:
    x-dockwriter-package: api      # or packages = { web = "api" } in the config
    ports: ["8000:8000"]
```

After `publish`, `compose.pin` rewrites these lines with digests
(`ghcr.io/acme/api@sha256:...`).

### Write `image:` yourself

In a `.j2` template you can write the image line with any properties you
like. Set `packages = []` so dockwriter leaves every service alone:

```toml
[tool.dockwriter.compose]
enabled = true
source = "compose.yaml.j2"
packages = []                      # don't touch image: lines
```

```yaml
# compose.yaml.j2
services:
  api:
    image: {{ images.api }}        # the full tag dockwriter builds: ghcr.io/acme/api:1.4.0
  web:
    image: ghcr.io/acme/shop/web:{{ packages.web.version }}   # your own naming
```

`images.<package>` is the first tag of each package that builds an image.
`packages.<package>.version`, `.name` and `.path` exist for every package of
the workspace. Names with `-` also have a `_` spelling for Jinja:
`{{ images.shop_api }}`, `{{ packages.shop_api.version }}`. Run
`dockwriter properties -p deploy` to see them all.

Writing the line yourself means you choose the name, and dockwriter doesn't
pin digests in it. If you want digests too, use `image.pinned_ref` of each
package in a hook, or let dockwriter fill in the lines.

| Step | Phase | What it does |
|---|---|---|
| `compose.render` | render | Writes `target/compose.yaml` with the image tags |
| `compose.check` | render | `docker compose config` (when docker compose is installed, or `check = true`) |
| `compose.pin` | publish | After the push, writes it again with digests (`repo@sha256:...`) |

The release zip includes the compose file, pinned after publish. Packages
that aren't part of the run (`-p deploy` on its own) get the tag their
config gives them. `${VAR}` that isn't a dockwriter property is left for
compose. The compose package must list its image packages in `depends_on`,
so they're built first; planning tells you if one is missing.

## Services you don't build

For Postgres, Redis and other images you don't build, put the version in a
property (`image = "postgres:${postgres_version}"`) and change it per release
with a profile. See [Profiles and releases](profiles.md#services-you-dont-build).
