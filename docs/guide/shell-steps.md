# Shell steps

Run your own commands as part of the lifecycle:

```toml
[[tool.dockwriter.steps]]
name = "tests"
phase = "validate"
run = "uv run pytest -q"

[[tool.dockwriter.steps]]
name = "migrations-check"
phase = "build"
after = ["docker.build"]
shell = true                          # pipes, &&, globs
run = "alembic check && echo ok"
env = { APP_VERSION = "${project.version}" }
```

Each entry takes `name`, `phase`, `run` (a string or a list), and optionally
`shell`, `cwd`, `env`, `after`, `order`, `enabled`, `override` and
`description`. `${...}` works in `run`, `cwd` and `env`. The command also gets
`DOCKWRITER_PACKAGE`, `DOCKWRITER_VERSION`, `DOCKWRITER_ROOT`,
`DOCKWRITER_TARGET` and `DOCKWRITER_DIST` (created by the steps that write
there; use `mkdir -p "$DOCKWRITER_DIST"` if your command does). A non-zero exit
stops the build.
Shell steps show up in `dockwriter plan`, and can be skipped and hooked like
any other step.
