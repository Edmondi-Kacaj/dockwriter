# Changing things without editing files

Most settings live in `pyproject.toml` (or `dockwriter.toml`). For a single
run, or a CI job, you can change almost all of them from the command line or
the environment instead. This page is the cheat sheet.

## See before you run

```bash
dockwriter plan build                 # the steps that would run, in order
dockwriter plan publish --all-steps   # also the disabled ones, and why
dockwriter properties                 # every property and where it comes from
dockwriter properties 'images.*'      # just some of them
dockwriter plugins                    # providers, builders, operations, hooks
```

`plan` and `properties` never build anything, so try every change below with
them first.

## Which image builder

```bash
DOCKWRITER_BUILDER=cli dockwriter build      # plain docker build / docker push
DOCKWRITER_BUILDER=bake dockwriter build     # docker buildx bake (multi-platform, cache)
DOCKWRITER_BUILDER=docker dockwriter build   # Docker Engine API, no CLI needed
```

Or for good: `builder = "cli"` in `[tool.dockwriter.docker]`. See
[Image builders](docker.md#image-builders-bake-cli-or-docker).

## Values: properties

From lowest to highest priority, so the last one wins:

```toml
[tool.dockwriter.workspace]          # root: every package
properties = { registry = "ghcr.io/acme", postgres_version = "16" }

[tool.dockwriter.properties]         # one package
postgres_version = "17"
```

```bash
dockwriter build -P prod                          # a profile's values
DOCKWRITER_VAR_POSTGRES_VERSION=17.2 dockwriter build
dockwriter build --set postgres_version=17.2      # the highest
dockwriter build --version 1.4.1                  # overrides project.version
```

## Sets of values: profiles

```bash
dockwriter publish --all -P prod
DOCKWRITER_PROFILES=prod,eu dockwriter publish --all
```

A profile can also skip steps (`skip = ["python.test"]`). See
[Profiles and releases](profiles.md).

## Steps: skip, only, override

```bash
dockwriter build --skip 'docker.*'          # globs work
dockwriter build --no-tests --no-lint
DOCKWRITER_SKIP="python.*" dockwriter build
dockwriter run publish --only               # just this phase, not the ones before
```

```toml
[tool.dockwriter]
skip = ["compose.check"]

[[tool.dockwriter.steps]]                   # replace a built-in step
name = "python.test"
override = true
phase = "build"
run = "uv run pytest -x -n auto"
```

## Packages

```bash
dockwriter build -p api -p worker      # these (and what they depend on, if built in the same run)
dockwriter build --all --keep-going    # everything; continue past failures
dockwriter -C services/api build       # as if started in that folder
```

## In CI

Everything above is an environment variable or a flag, so a CI job needs no
extra files:

```yaml
env:
  DOCKWRITER_BUILDER: bake
  DOCKWRITER_PROFILES: prod
  DOCKWRITER_REGISTRY_USERNAME: ${{ github.actor }}
  DOCKWRITER_REGISTRY_PASSWORD: ${{ secrets.GITHUB_TOKEN }}
run: dockwriter publish --all --json > result.json
```

When the built-in knobs aren't enough, write a step, hook or plugin:
see [Plugins](plugins.md) and the
[custom-plugins example](../examples.md#custom-plugins).
