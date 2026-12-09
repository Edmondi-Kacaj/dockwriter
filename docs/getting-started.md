# Getting started

## Install

dockwriter needs Python 3.11 or newer. Docker (with buildx) is only needed to
build images.

```bash
uv tool install dockwriter    # or: pipx install dockwriter
dockwriter --version
```

To try it without installing: `uvx dockwriter <command>`.

## Add it to a project

In your project folder:

```bash
dockwriter init --registry ghcr.io/your-org
```

```text
Found: uv project, Dockerfile, tests, ruff
Wrote pyproject.toml
```

`init` looks at the project and appends a `[tool.dockwriter]` section to
`pyproject.toml`. With a Dockerfile it turns on the image build; the rest is
written as comments you can uncomment. At the root of a uv workspace it also
configures every member. Use `--print` to see the config without writing it.

## See what would run

```bash
dockwriter plan build
```

```text
my-api
  validate
    + core.check-config
    + docker.tags
    + python.lint
  render
    (nothing to do)
  build
    + python.test
    + docker.build
```

Linting runs when ruff is configured, and tests when there are tests. Both go
through your toolchain (`uv run ruff check .`, `uv run pytest`) or your poe
tasks.

## Build

```bash
dockwriter build                # validate, render, build
dockwriter build --no-tests     # skip a step for this run
dockwriter publish              # ... and push the image
```

Output goes to `target/` in the package (`target/dist` for wheels and the
release zip). Use `--json` for a machine-readable result, and `-v` to see
every command.

## Add a compose file

```toml
[tool.dockwriter.compose]
enabled = true

[tool.dockwriter.compose.services.my-api]
ports = ["8000:8000"]
```

`dockwriter build` now also writes `target/compose.yaml` with the image it
just built. Run it with `docker compose -f target/compose.yaml up`.

## Next

- [Recipes](recipes/single-app.md) for complete setups.
- [Configuration](reference/config.md) for every key.
- [Command line](reference/cli.md) for every command and option.
