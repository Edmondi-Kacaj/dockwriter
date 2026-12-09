# Example: full stack (every feature)

A shop: a shared Python library, an API, a worker, a JavaScript frontend,
and a `deploy` package that turns them into a release with Postgres and
Redis. Five packages, three images, one command.

```text
pyproject.toml            uv workspace; properties and profiles for every package
libs/shop-core/           shared library: tests, lint, wheel (no image)
services/api/             image ghcr.io/your-org/shop/api   (uses shop-core)
services/worker/          image ghcr.io/your-org/shop/worker (uses shop-core)
web/                      Node frontend (dockwriter.toml): npm test, nginx config
                          template, image ghcr.io/your-org/shop/web
deploy/                   the release: compose.yaml (template + your services),
                          .env template, db/init.sql, release zip, a hook that
                          writes release.json
```

## Try it

```bash
cd examples/full-stack
uv sync --all-packages             # Python dependencies for every package
dockwriter packages                # build order: shop-core, shop-api, shop-worker, web, deploy
dockwriter plan build --all
dockwriter build --all             # tests, lint, 3 images, deploy/target/*
POSTGRES_PASSWORD=dev docker compose -f deploy/target/compose.yaml up
open http://localhost              # the frontend, which calls the API through nginx
```

A release:

```bash
dockwriter publish --all -P prod
# -> pushes shop/api, shop/worker, shop/web tagged 1.4.0 and "prod"
# -> deploy/target/compose.yaml uses postgres:17.2, redis:8, 3 workers,
#    and the images pinned to their @sha256 digests
# -> deploy/target/dist/deploy-1.4.0-release.zip with compose.yaml, .env, db/
```

## What each feature looks like here

| Feature | Where |
|---|---|
| uv workspace, build order (`depends_on`) | `pyproject.toml`, each package's `[tool.dockwriter] depends_on` |
| Shared lint/test settings | root `[tool.ruff]`, `[tool.pytest.ini_options]` |
| Library wheel | `libs/shop-core`: `[tool.dockwriter.python] build = true` |
| Image built from the workspace root | `services/*`: `context = "../.."` so `libs/` is in the image |
| Non-Python package, shell steps | `web/dockwriter.toml`: `[[dockwriter.steps]]` runs `npm test` |
| Jinja template feeding the Dockerfile | `web/nginx.conf.j2` -> `target/nginx.conf` |
| Properties for every package | root `[tool.dockwriter.workspace] properties` |
| Profiles (per release) | root `[tool.dockwriter.workspace.profiles.*]`, used with `-P prod` |
| Compose from your own template, writing `image:` itself | `deploy/compose.yaml.j2` (`{{ images.shop_api }}`) + `packages = []` |
| Third-party services with per-release versions | `postgres:{{ postgres_version }}` in the template, `redis:${redis_version}` in TOML |
| `.env` file, plain file copies | `deploy/.env.j2`, `[[dockwriter.ops]]` copies `db/init.sql` |
| Release zip pinned to digests | `deploy`: `[dockwriter.package.zip] pin_image_ref = true` |
| Hooks | `deploy/dockwriter_hooks.py` writes `target/release.json` |

## Changing a version for one release

Postgres, Redis and the worker count are properties. Their defaults are in the
root `pyproject.toml`; each profile overrides some of them:

```toml
[tool.dockwriter.workspace.profiles.prod]
properties = { postgres_version = "17.2", redis_version = "8", worker_replicas = "3" }
```

For a one-off change, `--set` beats everything:

```bash
dockwriter build -p deploy -P prod --set postgres_version=18
```

`dockwriter properties -p deploy -P prod` shows every value and where it
came from.
