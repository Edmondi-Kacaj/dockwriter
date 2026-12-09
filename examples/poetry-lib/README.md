# Example: Poetry library

A library with no Docker image: dockwriter lints, type-checks, tests, builds
the wheel and publishes it, all through Poetry.

```bash
cd examples/poetry-lib
poetry install
dockwriter plan publish
dockwriter build                      # poe lint, poe typecheck, poe test, poetry build
PYPI_TOKEN=pypi-... dockwriter publish  # ... and poetry publish to TestPyPI
```

What to look at in `pyproject.toml`:

- `[tool.poe.tasks]`: because `lint`, `test` and `typecheck` tasks exist,
  dockwriter runs them (`poetry run poe test`) instead of its defaults.
- `[tool.dockwriter.python]`: `build` and `publish` turn on the wheel and the
  upload; `password_env` names the variable that holds the token.
