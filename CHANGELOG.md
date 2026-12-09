# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/) (before 1.0, minor versions may
change the config format).

## [Unreleased]

### Added

- `cli` image builder: plain `docker build` and `docker push`. `auto` now
  tries `bake`, then `cli`, then the Docker API.
- `DOCKWRITER_BUILDER` picks the image builder for one run.
- `[python] skip_existing` (and `check_url` for uv): a release doesn't fail
  on a library whose version is already on the index.
- `packages.<name>.version`/`.name`/`.path` and `images.<name>` for every
  package of the workspace, so a compose template can write its own `image:`
  lines (`packages = []` leaves them alone).
- `examples/custom-plugins`, `examples/registries` (GitLab package registry,
  ghcr.io, CI files), and guides for registries and for changing settings
  without editing files.

### Fixed

- `publish_url` now renders `${...}` properties.
- A service marked `x-dockwriter-package` in your compose file no longer gets
  a second, generated service for the same package.

## [0.1.0]

First public release.

### Added

- Lifecycle `validate → render → build → package → publish` over named steps
  that declare what they need and produce; impossible plans fail before
  anything runs.
- Workspaces: uv workspace members and `dockwriter.toml` folders, built in
  `depends_on` order; `-p`, `--all`, `--keep-going`.
- Python: uv, poetry and pip toolchains detected from the project; lint
  (ruff), typecheck (mypy) and test (pytest) steps on by default when set up;
  poe tasks used when present; wheel build and publish.
- Docker: images built with `docker buildx bake` (or the Docker API),
  multi-platform, cache, secrets, OCI labels; push with digests;
  `dockwriter bakefile`.
- Docker Compose: `target/compose.yaml` with the images of the build, from
  scratch or from your own file; pinned to digests after publish; checked
  with `docker compose config`.
- Templates: Jinja2 and `${...}`, whole folders, strict by default, checked
  at plan time; git, project, build and image properties.
- Release zip, file operations, shell steps, hooks, local and installed
  plugins.
- Profiles: `-P prod` switches properties and skips per release
  (`[tool.dockwriter.workspace.profiles.*]`, `DOCKWRITER_PROFILES`).
- CLI: phase shortcuts, `plan`, `packages`, `properties`, `plugins`, `init`
  (detects the project and configures uv workspaces), `--json`, exit codes.
- Python API: `dockwriter.run`, `plan`, `load_workspace`, `properties`.

[Unreleased]: https://github.com/edmondkacaj/dockwriter/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/edmondkacaj/dockwriter/releases/tag/v0.1.0
