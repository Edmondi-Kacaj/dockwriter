# Python: tests, lint, wheels

For Python packages, dockwriter runs your checks and builds wheels with the
toolchain the project already uses. It's picked from the project's files:

| Toolchain | Picked when | Runs tools with | Builds / publishes with |
|---|---|---|---|
| `uv` | `uv.lock`, `[tool.uv]`, or a uv workspace root | `uv run` | `uv build`, `uv publish` |
| `poetry` | `poetry.lock` or `[tool.poetry]` | `poetry run` | `poetry build`, `poetry publish` |
| `pip` | any other Python project | the project's `.venv` python, `python -m` | `python -m build`, `twine upload` |

Checks are on by default when the project is set up for them:

| Step | Phase | On when | Runs |
|---|---|---|---|
| `python.lint` | validate | ruff is configured (`[tool.ruff]`, `ruff.toml`, or a ruff dependency) | `ruff check .` |
| `python.typecheck` | validate | `typecheck = true` (off by default) | `mypy .` |
| `python.test` | build | a `tests/` folder with tests, `conftest.py`, or pytest config | `pytest` |
| `python.build` | build | `build = true` | wheel and sdist into `target/dist` |
| `python.publish` | publish | `build = true` and `publish = true` | upload to `publish_url` (default PyPI) |

If the project defines a [poe](https://poethepoet.natn.io) task named
`lint`, `test` or `typecheck`, that task runs instead (`uv run poe test`).

```toml
[tool.dockwriter.python]
toolchain = "auto"                 # or uv, poetry, pip
lint = "auto"                      # true, false or auto
test = "auto"
typecheck = false
test_command = "pytest -q -m 'not slow'"   # run through the toolchain
build = true
publish = true
password_env = "PYPI_TOKEN"        # credentials only from the environment
skip_existing = true               # a version already on the index is skipped, not an error
```

`skip_existing` matters in monorepos: a release tag publishes every package,
but a library whose version didn't change is already on the index, and
indexes refuse the same file twice. With uv it runs
`uv publish --check-url <index>/simple/` (set `check_url` if your index's
simple API is elsewhere); Poetry and twine get `--skip-existing`.

Turn checks off per run, per package or for the whole workspace:

```bash
dockwriter build --no-tests --no-lint
```

```toml
[tool.dockwriter.python]     # one package
test = false

[tool.dockwriter.workspace]  # every package
skip = ["python.typecheck"]
```

A plugin can add a toolchain (PDM, Hatch...) by subclassing `Toolchain`; see
[the architecture page](../architecture.md).
