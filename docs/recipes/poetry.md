# Poetry project

Nothing special to set: with a `poetry.lock` or `[tool.poetry]`, dockwriter
runs tools with `poetry run`, builds with `poetry build` and publishes with
`poetry publish`.

```toml
[tool.dockwriter.python]
build = true
publish = true
publish_url = "https://upload.pypi.org/legacy/"   # default: PyPI
password_env = "PYPI_TOKEN"
```

```bash
dockwriter build      # poetry run ruff check . -> poetry run pytest -> poetry build
PYPI_TOKEN=... dockwriter publish
```

If you use [poethepoet](https://poethepoet.natn.io), tasks named `lint`,
`test` and `typecheck` run instead of the defaults (`poetry run poe test`).
