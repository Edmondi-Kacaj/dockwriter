# Lifecycle and steps

| Phase | What happens |
|---|---|
| `validate` | Check config, templates and Dockerfiles; lint; compute image tags |
| `render` | Run file operations, render templates and the compose file into `target/` |
| `build` | Run tests, build Python packages and Docker images |
| `package` | Create the release zip |
| `publish` | Push images and packages; re-pin the release zip to image digests |

Like Maven, asking for a phase runs all phases before it. `dockwriter run
publish` runs all five. Use `--only` to run exactly the phases you list.

Each phase is made of named steps (`docker.build`, `registry.push`, ...) that
declare what they need and produce. If you ask for something impossible, such
as `run publish --only` (pushing an image that this run doesn't build),
dockwriter stops before doing anything and tells you why. See
[the architecture page](../architecture.md) for how it fits together.

## Skipping and overriding steps

Skip steps by name or glob, from the most specific to the widest:

```bash
dockwriter run publish --skip registry.push       # this run
DOCKWRITER_SKIP="python.*" dockwriter run build   # this run, from CI variables
```

```toml
[tool.dockwriter]            # one package
skip = ["docker.*"]

[tool.dockwriter.workspace]  # every package (workspace root only)
skip = ["python.lint"]
```

To replace a step, give your step the same name and `override = true`. Skip
patterns, hooks and `after` lists that name the step keep working:

```toml
[[tool.dockwriter.steps]]
name = "docker.build"
override = true
phase = "build"
run = "docker buildx bake"
```

A shell step doesn't hand an image object to later steps, so after this
`registry.push` can't run (planning tells you so). A Python plugin can
override it and still produce the image (see [Plugins](plugins.md)).
