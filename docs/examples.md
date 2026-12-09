# Examples

Seven complete projects live in
[`examples/`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples).
CI builds every one of them for real on each change, so they always work
with the current version.

| Example | Toolchain | Packages | Images | Shows |
|---|---|---|---|---|
| [single-app](#single-app) | uv | 1 | 1 | the basics: lint, tests, image, compose |
| [poetry-lib](#poetry-lib) | Poetry | 1 | 0 | a library: poe tasks, typecheck, wheel, publish to an index |
| [pip-app](#pip-app) | pip | 1 | 1 (2 platforms) | no uv or Poetry, `default_phases`, multi-arch, OCI labels |
| [uv-monorepo](#uv-monorepo) | uv | 3 | 2 | workspace, build order, a compose-only package |
| [full-stack](#full-stack) | uv + Node | 5 | 3 | everything: shared lib, frontend, templates, profiles, Postgres, hooks, release zip |
| [registries](#registries) | uv | 4 | 2 | a private PyPI (GitLab), images on ghcr.io, compose pulling from there, CI for GitHub and GitLab |
| [custom-plugins](#custom-plugins) | uv | 1 | 0 | your own plugin, steps, operation, Jinja filter and hooks |

Start with **single-app** to see the shape, then **full-stack** to see what a
real product looks like.

## What is a "package"?

dockwriter builds **packages**. A package is any folder with dockwriter
config: a `pyproject.toml` with `[tool.dockwriter]`, or a `dockwriter.toml`.
In a monorepo, a package can be:

- a **Python service** that becomes an image (an API, a worker, a scheduler);
- a **Python library** shared by the services, tested and maybe published as a
  wheel, but with no image;
- a **frontend** or any non-Python part (Node, Go, static files): its own tools
  run as shell steps, and it can build an image too;
- a **deploy/release** folder that builds nothing itself and only produces the
  compose file, `.env`, and a release zip for the packages it depends on.

`depends_on` sets the order: libraries first, then the services that use them,
then the frontend, then the release.

## single-app

[`examples/single-app`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples/single-app):
one HTTP service managed with uv.

```bash
cd examples/single-app
dockwriter build      # uv run ruff check . -> uv run pytest -> image -> target/compose.yaml
docker compose -f target/compose.yaml up
```

The whole config is the last 15 lines of `pyproject.toml`: an image, a
registry, and a compose file with one port and one environment variable.

## poetry-lib

[`examples/poetry-lib`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples/poetry-lib):
a library with no Docker at all. Shows that dockwriter isn't only for
containers.

```bash
cd examples/poetry-lib
poetry install
dockwriter build                         # poe lint -> poe typecheck -> poe test -> poetry build
PYPI_TOKEN=pypi-... dockwriter publish   # ... -> poetry publish to TestPyPI
```

- Because `[tool.poe.tasks]` defines `lint`, `test` and `typecheck`,
  dockwriter runs those tasks instead of its defaults.
- `typecheck = true` turns on mypy (off by default).
- A token in `PYPI_TOKEN` is passed to Poetry; it is never written anywhere.

## pip-app

[`examples/pip-app`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples/pip-app):
setuptools, `requirements.txt` and a virtualenv, the way many older projects
work.

```bash
cd examples/pip-app
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt -e .
dockwriter            # default_phases = ["build"]
```

- No uv or Poetry files, so dockwriter uses **pip**: `.venv/bin/python -m pytest`.
- `lint = false` because this project has no linter; `test_command` sets the
  test command.
- The image is built for `linux/amd64` and `linux/arm64`, gets OCI labels
  (version, git commit, build time), and a tag with the build date.

## uv-monorepo

[`examples/uv-monorepo`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples/uv-monorepo):
two services and a `deploy` folder.

```bash
cd examples/uv-monorepo
dockwriter packages              # api, worker, deploy
dockwriter build --all
docker compose -f deploy/target/compose.yaml up
```

- The root sets `registry` once for every package
  (`[tool.dockwriter.workspace] properties`).
- `deploy/` is a `dockwriter.toml` with no image; it depends on both services
  and writes the stack's compose file with their images, plus Redis.

## full-stack

[`examples/full-stack`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples/full-stack):
a small shop with every feature in use.

```text
libs/shop-core      Python library          tests, lint, wheel
services/api        Python service          image shop/api      (includes shop-core)
services/worker     Python service          image shop/worker   (includes shop-core)
web                 Node frontend + nginx   npm test, nginx.conf template, image shop/web
deploy              the release             compose.yaml, .env, db/init.sql, zip, release.json
```

```bash
cd examples/full-stack
uv sync --all-packages
dockwriter build --all                # dev values: postgres:16, redis:7, 1 worker
dockwriter publish --all -P prod      # prod values: postgres:17.2, redis:8, 3 workers, digests
```

How the pieces fit:

1. **Build order** comes from `depends_on`: shop-core → shop-api → shop-worker
   → web → deploy.
2. **Images that need the shared library** are built from the workspace root
   (`context = "../.."`), so the Dockerfile can `COPY libs/shop-core`.
3. **The frontend** has a `dockwriter.toml`, runs `npm test` as a shell step,
   and renders `nginx.conf.j2` into `target/`, which its Dockerfile copies.
   The server name comes from `${domain}`, which changes per profile.
4. **The release** (`deploy/`) starts from its own `compose.yaml.j2` and
   writes every `image:` line itself, with `{{ images.shop_api }}` (the tag
   dockwriter builds) and `{{ packages.web.version }}`; `packages = []` tells
   dockwriter not to touch them. Postgres and Redis get versions from
   properties.
   `[[dockwriter.ops]]` copies `db/init.sql`, `.env.j2` becomes `target/.env`,
   and after `publish` the compose file and zip use `@sha256` digests.
5. **Profiles** in the root `pyproject.toml` hold what changes per release.
   See [Profiles and releases](guide/profiles.md).
6. **A hook** (`deploy/dockwriter_hooks.py`) writes `target/release.json`
   listing the images of the release, after the compose file is written and
   again after it's pinned.

The result after `dockwriter package --all -P prod`:

```text
deploy/target/
  compose.yaml          name: shop-prod, postgres:17.2, redis:8-alpine, 3 workers
  .env                  APP_ENV=prod, APP_DOMAIN=shop.example, ...
  db/init.sql
  release.json          {"release": "1.4.0", "profiles": "prod", "images": {...}}
  dist/deploy-1.4.0-release.zip
```

## registries

[`examples/registries`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples/registries):
publishing somewhere other than PyPI and Docker Hub.

```text
libs/acme-money      library       wheel  -> GitLab package registry (private PyPI)
services/payments    service       image  -> ghcr.io/your-org/acme/payments
services/notifier    service       image  -> ghcr.io/your-org/acme/notifier
deploy               the release   compose.yaml pulling both from ghcr.io, plus Postgres
ci/                  github-actions.yml and gitlab-ci.yml, ready to copy
```

```bash
cd examples/registries
uv sync --all-packages
dockwriter build --all
dockwriter publish --all -P gitlab    # same, but images to GitLab's registry
```

1. **Where things go** is two workspace properties, `image_registry` and
   `python_index`. Profiles (`-P gitlab`, `-P aws`) or `--set` change them
   for every package at once.
2. **The library** sets `publish_url = "${python_index}"` and reads its
   credentials from `PYPI_USERNAME` / `PYPI_PASSWORD`; in GitLab CI those are
   `gitlab-ci-token` and `$CI_JOB_TOKEN`.
3. **The images** push with `DOCKWRITER_REGISTRY_USERNAME` /
   `DOCKWRITER_REGISTRY_PASSWORD`; on GitHub Actions that is `github.actor`
   and `GITHUB_TOKEN`, no secret to create.
4. **The compose file** marks services with `x-dockwriter-package`, so it
   pulls from whatever registry the images went to, pinned to digests after
   `publish`.
5. **`ci/gitlab-ci.yml`** keeps everything on GitLab with no secrets to set
   up: on a `v*` tag it uploads the wheel to the project's package registry,
   pushes the images to its container registry, uploads the release zip and
   creates a GitLab release linking all of them.

See [Where to publish: registries](guide/registries.md) for every registry's
URL and login.

## custom-plugins

[`examples/custom-plugins`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples/custom-plugins):
what to do when the built-in steps aren't enough. Everything is in the
folder; nothing to install.

```bash
cd examples/custom-plugins
dockwriter plugins        # "plugins/acme.py" next to the built-ins
dockwriter package
ls target                 # version.json, BUILD_INFO, RELEASE.md, dist/SHA256SUMS
```

| What | Where | Kind |
|---|---|---|
| writes `target/version.json` | `plugins/acme.py` | a `Step` with its own config section `[tool.dockwriter.version_file]` |
| writes `target/dist/SHA256SUMS` | `plugins/acme.py` | a `Step` ordered `after` the zip and wheel |
| `type = "write"` in `[[tool.dockwriter.ops]]` | `plugins/acme.py` | an `Operation` |
| `{{ ... \| slug }}` in a template | `plugins/acme.py` | a Jinja filter |
| posts to a webhook after publish | `plugins/acme.py` | a hook shipped by the plugin |
| fails when CHANGELOG.md lacks the version | `dockwriter_hooks.py` | a `before` hook |
| warns about slow steps | `dockwriter_hooks.py` | an `around` hook on every step |
| lint also checks formatting | `pyproject.toml` | a shell step with `override = true` |
| `compile` before the tests | `pyproject.toml` | a new shell step |

The plugin is plain Python: a `Plugin` class listing what it adds. To use it
in several repositories, move it into a package and register it under the
`dockwriter.plugins` entry point; see [Plugins](guide/plugins.md).
