# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/) (before 1.0, minor versions may
change the config format).

## [Unreleased]

## [0.1.0] - 2026-12-09

First public release.

### Added

- Lifecycle `validate → render → build → package → publish` over named steps
  that declare what they need and produce; impossible plans fail before
  anything runs.
- Workspaces and monorepos: uv workspace members and `dockwriter.toml`
  folders, built in `depends_on` order; `-p`, `--all`, `--keep-going`.
- Python: uv, Poetry and pip toolchains detected from the project; lint
  (ruff), typecheck (mypy) and test (pytest) on by default when set up; poe
  tasks used when present; wheel and sdist into `target/dist`.
- Python publishing to PyPI or any index with `publish_url`, credentials only
  from environment variables (`username_env`, `password_env`), and
  `skip_existing` (plus `check_url` for uv) so a monorepo release doesn't
  fail on a version that is already on the index.
- Docker: images built with `docker buildx bake`, plain `docker build`
  (`builder = "cli"`) or the Docker API; `auto` tries them in that order and
  `DOCKWRITER_BUILDER` picks one for a single run. Multi-platform, cache,
  secrets and OCI labels; push to any registry with digests;
  `dockwriter bakefile`.
- Docker Compose: `target/compose.yaml` generated from scratch or from your
  own file or Jinja template, either with services marked
  `x-dockwriter-package` or with `image:` lines you write yourself using
  `images.<name>` and `packages.<name>.version`; checked with
  `docker compose config`; pinned to digests after publish.
- Templates: Jinja2 and `${...}`, whole folders, strict by default, checked
  at plan time; git, project, build and image properties.
- Profiles (`-P prod`, `DOCKWRITER_PROFILES`) that switch properties and
  skips; variables from `--set` and `DOCKWRITER_VAR_<NAME>`.
- Release zip, file operations, shell steps (with `override` to replace a
  built-in step), hooks (`before`, `around`, `after`, `on_error`, `always`),
  and local or installed plugins through the `dockwriter.plugins` entry
  point.
- CLI: phase shortcuts, `plan`, `packages`, `properties`, `plugins`, `init`
  (detects the project and configures uv workspaces), `--json`, and exit
  codes `0` ok, `1` a step failed, `2` bad config, `130` interrupted.
- Python API: `dockwriter.run`, `plan`, `load_workspace`, `properties`.
- Documentation site and seven examples (`single-app`, `poetry-lib`,
  `pip-app`, `uv-monorepo`, `full-stack`, `registries`, `custom-plugins`),
  built in CI.

[Unreleased]: https://github.com/Edmondi-Kacaj/dockwriter/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Edmondi-Kacaj/dockwriter/releases/tag/v0.1.0
