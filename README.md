# dockwriter

[![CI](https://github.com/Edmondi-Kacaj/dockwriter/actions/workflows/ci.yml/badge.svg)](https://github.com/Edmondi-Kacaj/dockwriter/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/dockwriter)](https://pypi.org/project/dockwriter/)
[![Python](https://img.shields.io/pypi/pyversions/dockwriter)](https://pypi.org/project/dockwriter/)
[![License](https://img.shields.io/pypi/l/dockwriter)](LICENSE)

**One build command for Python projects and monorepos.** dockwriter runs your
tests and linters, builds Docker images with BuildKit, writes compose files
that point at those images, packages releases and publishes them, all
configured in the `pyproject.toml` you already have.

```bash
uvx dockwriter init     # look at the project, write a starter config
uvx dockwriter build    # lint -> tests -> image -> compose.yaml
```

**[Documentation](https://edmondi-kacaj.github.io/dockwriter/)** ·
[Getting started](https://edmondi-kacaj.github.io/dockwriter/getting-started/) ·
[Recipes](https://edmondi-kacaj.github.io/dockwriter/recipes/single-app/) ·
[Why dockwriter](https://edmondi-kacaj.github.io/dockwriter/why/)

> Status: 0.1, early. The config format may still change before 1.0; changes
> are listed in the [changelog](CHANGELOG.md).

## What it looks like

```toml
[project]
name = "my-api"
version = "1.2.0"

[tool.dockwriter.docker]
enabled = true
tags = ["${project.version}", "latest"]

[tool.dockwriter.registry]
enabled = true
url = "ghcr.io/acme"

[tool.dockwriter.compose]
enabled = true
```

```bash
dockwriter plan publish   # what would run, checked before anything runs
dockwriter build          # uv run ruff check . -> uv run pytest -> docker buildx bake -> target/compose.yaml
dockwriter publish        # ... push, and pin the compose file to the pushed digests
```

## Features

- **Maven-style lifecycle**: `validate → render → build → package → publish`.
  Asking for a phase runs the ones before it.
- **Your toolchain**: uv, poetry or pip, detected from the project. Runs ruff
  and pytest (or your poe tasks) by default when they're set up; skip with
  `--no-tests`, per package or for the whole workspace.
- **Docker images** with `docker buildx bake`: multi-platform, cache, secrets,
  OCI labels. One `docker-bake.json` for the whole repo with `dockwriter bakefile`.
- **Compose files** with the images of the build, pinned to digests after
  publishing.
- **Monorepos**: uv workspaces and any folder with a `dockwriter.toml`, built
  in `depends_on` order.
- **Templates**: Jinja2 or `${...}`, with git, project and image properties.
- **Profiles** for releases: `-P prod` switches values such as the Postgres
  version or the number of workers.
- **Extensible**: hooks before/around/after any step, your own shell steps,
  and plugins that add steps, toolchains, image builders, template engines or
  commands.
- **CLI and library**: `--json` output, clear exit codes, and the same thing
  from Python with `dockwriter.run(...)`.

## Install

```bash
uv tool install dockwriter    # or: pipx install dockwriter
```

Python 3.11+. Docker with buildx is needed only to build images.

## Examples

| Example | What it shows |
|---|---|
| [single-app](examples/single-app) | uv, lint, tests, an image and a compose file |
| [poetry-lib](examples/poetry-lib) | a Poetry library: poe tasks, mypy, wheel published to an index |
| [pip-app](examples/pip-app) | plain pip and requirements.txt, multi-arch image |
| [uv-monorepo](examples/uv-monorepo) | two services and a compose-only deploy package |
| [full-stack](examples/full-stack) | shared lib, API, worker, Node frontend, templates, Postgres/Redis, profiles, hooks, release zip |

They're explained in the [examples guide](https://edmondi-kacaj.github.io/dockwriter/examples/).

## Contributing

Issues and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md)
and [the architecture](docs/architecture.md).

## License

[Apache-2.0](LICENSE)
