# Contributing to dockwriter

Thanks for helping. Bug reports, docs fixes, recipes and plugins are all
welcome.

## Set up

```bash
git clone https://github.com/Edmondi-Kacaj/dockwriter
cd dockwriter
uv sync
uv run pytest
```

Before opening a pull request:

```bash
uv run ruff format src tests examples
uv run ruff check .
uv run mypy
uv run pytest
```

Docs are in `docs/` and built with [Zensical](https://zensical.org):
`uvx zensical serve` and open http://localhost:8000.

## Where things are

[docs/architecture.md](docs/architecture.md) explains the objects (steps,
providers, plugins, toolchains, image builders) and how a run works. Most
features are a provider with a config section and a few steps; the
"Adding things" section there shows where each kind of change goes.

Tests never call Docker or real toolchains: `tests/conftest.py` fakes the
Docker API and turns off `docker buildx` and `docker compose`, and the
Python tests record commands instead of running them.

## Pull requests

- One change per pull request, with a test.
- New behaviour or config: update the docs page and `CHANGELOG.md`
  (under "Unreleased").
- Something that could be a plugin probably should be; ask in an issue
  first if you're unsure.

## Releasing (maintainers)

1. Move the "Unreleased" changelog entries under the new version.
2. Set `version` in `pyproject.toml`, run `uv lock`, commit.
3. Tag and push: `git tag v0.2.0 && git push --tags`. The release workflow
   tests, publishes to PyPI (trusted publishing) and creates the GitHub
   release.
