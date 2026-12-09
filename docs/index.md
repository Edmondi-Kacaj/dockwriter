# dockwriter

**One build command for Python projects and monorepos.** dockwriter runs your
tests and linters, builds Docker images with BuildKit, writes compose files
that point at those images, packages releases and publishes them, configured
in the `pyproject.toml` you already have.

```bash
uvx dockwriter init     # look at the project, write a starter config
uvx dockwriter build    # lint -> tests -> image -> compose.yaml
```

## Why use it

- **One config, not five files.** No Makefile, bake file, compose file and CI
  script kept in sync by hand. `[tool.dockwriter]` in `pyproject.toml` (or a
  `dockwriter.toml` for non-Python folders) is the whole setup.
- **Monorepos without glue.** Every package of a uv workspace builds in
  dependency order. The compose file of your stack gets the exact images
  built in that run, and their digests after publishing.
- **Your tools, not ours.** It uses uv, poetry or pip (whichever the project
  uses), your poe tasks, ruff, pytest, `docker buildx bake`. It doesn't
  replace them; it runs them in the right order.
- **Fails before it starts.** Config, templates and impossible plans
  (`publish` without a build) are checked before anything runs, with the file
  and line.
- **Everything is a plugin.** Steps, toolchains, image builders, template
  engines and commands are plain Python objects. Add yours in a file next to
  your project, or publish a plugin package.

## The lifecycle

Like Maven, a build is a fixed set of phases, and asking for one runs all the
phases before it:

| Phase | What happens |
|---|---|
| `validate` | Check config and templates, lint, compute image tags |
| `render` | Render templates and the compose file into `target/` |
| `build` | Run tests, build wheels and Docker images |
| `package` | Create the release zip |
| `publish` | Push images and wheels, pin the compose file to digests |

## Next

- [Getting started](getting-started.md): install and first build in five minutes.
- [Examples](examples.md): five complete projects, from one app to a full stack.
- [Recipes](recipes/single-app.md): one app, a uv monorepo, poetry, a frontend.
- [Why dockwriter](why.md): how it compares with Make, Pants, Earthly and Tilt.
