# Configuration

| Key | Meaning |
|---|---|
| `target_dir` / `dist_dir` | Build output folders (default `target`, `target/dist`). Must be inside the package folder. |
| `default_phases` | Phases to run when none are given on the command line |
| `depends_on` | Packages that must build first |
| `required_props` | Properties that must have a value |
| `skip` | Step names or globs to skip for this package |
| `hooks` | Hook files/folders (default `dockwriter_hooks/` and `dockwriter_hooks.py`) |
| `plugins` | Local plugins: `.py` files, folders, or `module:attribute` |
| `[[steps]]` | Your own commands as steps (see [Shell steps](../guide/shell-steps.md)) |
| `[workspace]` | Root only: `skip`, `properties`, `plugins` and `profiles` for every package |
| `[properties]` | Your own values for `${...}` |
| `[profiles.<name>]` | `properties` and `skip` used with `-P <name>` (see [Profiles](../guide/profiles.md)) |
| `strict_props` | Fail on unknown `${...}` placeholders |
| `[templates]` | `"src" = "dest"` files and folders, plus `engine`, `strict`, `search_path` |
| `[[ops]]` | File operations: `copy`, `move`, `mkdir`, `remove` (all write only inside `target/`) |
| `[docker]` | `enabled`, `builder` (`auto`, `bake`, `cli`, `docker`), `image_name`, `tags`, `dockerfile`, `context`, `target`, `build_args`, `labels`, `oci_labels`, `platforms`, `cache_from`, `cache_to`, `secrets`, `ssh`, `pull`, `no_cache` (see [Docker images](../guide/docker.md)) |
| `[registry]` | `enabled`, `url`, `repository`, `username_env`, `password_env` |
| `[python]` | `toolchain`, `lint`, `test`, `typecheck`, `lint_command`, `test_command`, `typecheck_command`, `build`, `publish`, `out_dir`, `publish_url`, `username_env`, `password_env`, `skip_existing`, `check_url` (see [Python](../guide/python.md)) |
| `[compose]` | `enabled`, `file`, `source`, `name`, `packages`, `services`, `volumes`, `networks`, `pin`, `check` (see [Docker Compose](../guide/compose.md)) |
| `[package.zip]` | `enabled`, `filename`, `include`, `pin_image_ref` |

Registry credentials are read from environment variables only
(`DOCKWRITER_REGISTRY_USERNAME` / `DOCKWRITER_REGISTRY_PASSWORD` by default).

Unknown keys and sections are errors, so typos are caught.

Folders without a `pyproject.toml` (for example a frontend) can use a
`dockwriter.toml` with the same keys, plus `[package] name/version`. A folder
can't configure dockwriter in both files.
