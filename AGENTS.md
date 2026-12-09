# AGENTS.md

Instructions for AI coding agents (Claude Code, Codex, Copilot, Cursor,
Gemini and others) working on this repository. Humans: see
[CONTRIBUTING.md](CONTRIBUTING.md); everything here applies to you too.

## Project overview

**dockwriter** is a Maven-style build tool for Python projects and
monorepos. It runs a fixed lifecycle over every package of a workspace:

```text
validate → render → build → package → publish
```

and in it lints and tests Python code (uv, Poetry or pip), renders templates,
builds Docker images (buildx bake, `docker build` or the Docker API), writes
Docker Compose files with the images of the build, zips a release and
publishes wheels and images. It is a **build tool only**: it never starts
containers (`docker compose up` is the user's job).

- Python 3.11+, distributed on PyPI as `dockwriter`, Apache-2.0.
- CLI built on `argparse` (no click/typer); a Python API in
  `dockwriter.api`.
- Config lives in `[tool.dockwriter]` in `pyproject.toml`, or in a
  `dockwriter.toml` for folders that aren't Python packages.

## Setup and commands

```bash
uv sync                                   # install everything, including dev tools
uv run pytest                             # all tests (fast, no Docker needed)
uv run pytest tests/test_compose.py -k pin   # one file / one test
uv run ruff format src tests examples     # format
uv run ruff check .                       # lint
uv run mypy                               # type check (strict)
uv run dockwriter --help                  # the CLI from this checkout
uv run dockwriter -C examples/single-app plan build   # try it on an example
uvx zensical serve                        # docs at http://localhost:8000
```

Before you say a change is done, run **all four**: `ruff format --check src
tests examples`, `ruff check .`, `mypy`, `pytest`. CI runs exactly these.

## Repository layout

```text
src/dockwriter/
  core/          context, artifacts, phases, properties, paths, errors
  config/        pydantic schema (SectionModel) and the TOML loader
  engine.py      plans and runs packages; property layers; profiles
  steps/         Step base class and the planner (requires/produces/after/order)
  providers/     features: python, docker (+ builders, bake), registry, compose,
                 templates, resources, bundle, shell, core
  plugins/       Plugin object, entry point loading, the built-in plugins
  hooks/         before / around / after / on_error / always
  templating/    template engines (simple ${...} and Jinja2)
  operations/    file operations (copy, mkdir, move, remove)
  cli/           Command objects, one module per command
  workspace/     package discovery (uv workspaces, dockwriter.toml folders)
  api.py         public Python API: run, plan, load_workspace, properties
tests/           pytest; conftest.py fakes Docker and external tools
examples/        seven real projects, built in CI and in tests/test_examples.py
docs/            the documentation site (Zensical, nav in mkdocs.yml)
```

Read [docs/architecture.md](docs/architecture.md) before changing the
engine, the planner or the plugin system.

## How the code is organised

- **Everything is a plugin.** Built-in features are `Plugin` objects in
  `plugins/builtin.py`, registered through the same `dockwriter.plugins`
  entry point as third-party ones. A new feature is usually a provider (a
  `ConfiguredProvider` with a `SectionModel` config) plus a few `Step`s.
- **Steps declare, the planner decides.** A step says which artifacts it
  `requires` and `produces`, and what it runs `after`. Don't call steps from
  other steps; add an artifact or an ordering instead. Impossible plans must
  fail at plan time with a `ConfigError`, before anything runs.
- **Config is validated.** Every section is a pydantic `SectionModel` with
  `extra="forbid"`, so typos are errors. New options need a default, a
  docstring, and a line in `docs/reference/config.md`.
- **Properties** (`${name}` / `{{ name }}`) come in layers; see
  `Engine.create_context` and `docs/guide/templates.md`. Don't read environment
  variables directly in steps; go through properties or the config's
  `*_env` fields.
- **External programs** run through `dockwriter.core.process.run_command`,
  never `subprocess` directly in steps, so tests can fake them.
- **Errors**: raise `ConfigError` (bad config, exit 2) or `LifecycleError`
  (a step failed, exit 1) with a message that starts with `[<package>]` and
  says how to fix it.

## Code style

- Formatting and imports: ruff, line length 100. Don't fight the formatter.
- Fully typed; `mypy --strict` must pass for `src/`. Use
  `from __future__ import annotations`.
- Docstrings on public classes and functions; comments explain *why*.
- Small, plain objects over clever abstractions. No new runtime dependency
  without a good reason (current ones: pydantic, jinja2, pyyaml, docker).
- User-facing text (errors, CLI help, docs) is short, plain English, and
  tells the user what to do next.

## Tests

- Every change comes with a test. Bug fixes get a test that fails without
  the fix.
- Tests **never** call Docker, a registry or a real toolchain.
  `tests/conftest.py` turns off buildx, the docker CLI builder and compose;
  Python tests record commands via the `calls` fixture instead of running
  them. Patch `dockwriter.core.process.run_process`, not `subprocess`.
- Use `tmp_path` and the `write` fixture to build small projects; see
  `tests/helpers.py` for `APP` and `run()`.
- Changing an example? Update `tests/test_examples.py`, and the examples job
  in `.github/workflows/ci.yml` if the commands change.

## Docs and changelog

- User-visible changes update the matching page in `docs/` and add a line
  under **Unreleased** in `CHANGELOG.md`.
- New pages must be added to `nav` in `mkdocs.yml`.
- Keep the README short; details belong in `docs/`.

## Commits and pull requests

Follow [COMMIT_GUIDELINES.md](COMMIT_GUIDELINES.md) (Conventional Commits,
e.g. `fix(compose): ...`). One logical change per commit; every commit
passes the checks.

Agents: **do not commit, push, tag or open pull requests unless the
maintainer asks you to**, and don't add `Co-authored-by` or other generated
trailers. Never run `publish`, `uv publish`, `docker push` or anything that
releases to PyPI or a registry.

## Boundaries

- Don't edit `uv.lock` by hand; use `uv lock` / `uv add`.
- Don't commit build output: `target/`, `dist/`, `.venv/`, caches, or
  generated files in `examples/*/target`.
- Don't add secrets, tokens or real registry names to examples; use
  `your-org`, `example.com` and environment variables.
- Don't change the public API (`dockwriter.api`, `Plugin`, `Step`,
  `Provider`, hook decorators, config keys) without a changelog entry; a
  breaking change needs `!` in the commit and a migration note.
- Ask before large refactors or new dependencies.
