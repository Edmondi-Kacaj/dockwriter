# Why dockwriter

Most Python teams ship containers with a mix of a Makefile, shell scripts, a
`docker-bake.hcl` or `docker build` lines, a compose file with hand-edited
tags, and CI YAML that calls all of it. Each piece is simple; keeping them in
step isn't. dockwriter replaces the glue, not the tools.

| | dockwriter | Make / scripts | Pants, Bazel | Earthly, Dagger | Tilt, Skaffold |
|---|---|---|---|---|---|
| Config | `pyproject.toml` | Makefile + scripts | BUILD files everywhere | Earthfile / code | Tiltfile / YAML |
| Learning curve | an afternoon | none, then grows | weeks | days | days |
| Uses uv / poetry / pip as is | yes | by hand | own resolver | inside containers | no |
| Monorepo build order | `depends_on` | by hand | yes, fine-grained | yes | per resource |
| Compose file with built images and digests | yes | by hand | no | no | dev loop only |
| Checks before running anything | yes | no | yes | partly | partly |
| Main use | build and release | anything | large repos, caching | reproducible CI | local dev loop |

**Choose dockwriter** when your project is Python, lives in one repo (one
package or many), ships Docker images, and you want builds to be one command
locally and in CI without adopting a new build language.

**Choose something else** when you need hermetic, fine-grained caching across
thousands of targets (Pants, Bazel), builds that are mostly not Python, or a
live-reload dev loop on Kubernetes (Tilt, Skaffold). These can be combined:
dockwriter's compose output works fine as Tilt's input.

## Design choices

- **Phases, not tasks.** A fixed lifecycle makes every project feel the same:
  `dockwriter build` and `dockwriter publish` mean the same thing in every repo.
- **Plan, then run.** Everything that can be checked is checked before the
  first command runs.
- **Plain objects.** Steps, toolchains and builders are Python classes, so
  extending dockwriter is writing Python, not learning a plugin DSL. See the
  [architecture](architecture.md).
