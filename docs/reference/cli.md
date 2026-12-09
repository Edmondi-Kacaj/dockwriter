# Command line

| Command | What it does |
|---|---|
| `run <phases>` / `validate` `render` `build` `package` `publish` | Run the lifecycle |
| `plan <phases>` | The steps that would run, without running them (`--all-steps` adds disabled ones) |
| `packages` | The workspace's packages in build order (`*` marks the current one) |
| `properties [names]` | Properties and where each comes from, e.g. `dockwriter properties 'git.*'` |
| `plugins` | Loaded plugins and what they add (`-p <package>` adds that package's own) |
| `bakefile` | One `docker-bake.json` for the selected packages (`-o` to write a file) |
| `init` | Add a starter config (`--print` to only show it) |

Useful options:

- Choosing packages: `-p api -p worker`, `--all`. Default: the package you're in.
- `-k` / `--keep-going`: when a package fails, still build the ones that don't
  depend on it, then fail.
- `--json`: the result as JSON on stdout (`run`, `plan`, `packages`,
  `properties`, `plugins`). For `run` it is printed even when the build fails.
- `-P` / `--profile <name>`: use a [profile](../guide/profiles.md) (repeatable;
  also `DOCKWRITER_PROFILES=prod,eu`).
- `--no-tests`, `--no-lint`: skip `python.test`, or `python.lint` and
  `python.typecheck`.
- `--dry-run`, `--no-clean`, `--set key=value`, `--version 1.2.3`.
- Before or after the command: `-C <dir>` (run as if started there), `-v` / `-vv`
  (more output), `-q` (errors only), `--debug` (tracebacks), `--color`.
  `NO_COLOR` and `FORCE_COLOR` are respected.
- Environment: `DOCKWRITER_BUILDER` (bake, cli, docker), `DOCKWRITER_PROFILES`,
  `DOCKWRITER_SKIP`, `DOCKWRITER_VAR_<NAME>`. See
  [Changing things without editing files](../guide/configuration.md).

Exit codes: `0` success, `1` a step or package failed, `2` invalid config,
impossible plan or bad arguments, `130` interrupted.

Progress goes to stderr and results to stdout, so
`dockwriter build --json > result.json` works.
