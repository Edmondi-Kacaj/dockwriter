# Docker images

```toml
[tool.dockwriter.docker]
enabled = true
tags = ["${project.version}", "${git.short_commit}", "latest"]
platforms = ["linux/amd64", "linux/arm64"]
target = "runtime"                                  # multi-stage target
build_args = { PYTHON = "3.13" }
cache_from = ["type=gha"]                           # BuildKit cache
cache_to = ["type=gha,mode=max"]
secrets = ["id=npm,env=NPM_TOKEN"]                  # RUN --mount=type=secret,id=npm
```

## Image builders: bake, cli or docker

Images are built by an image builder. Pick one with `builder`, or for a single
run with the `DOCKWRITER_BUILDER` environment variable:

```toml
[tool.dockwriter.docker]
builder = "cli"        # auto (default) | bake | cli | docker
```

```bash
DOCKWRITER_BUILDER=cli dockwriter build      # just this run
```

| Builder | Runs | Use it when |
|---|---|---|
| `bake` | `docker buildx bake` with `target/docker-bake.json` | the default: multi-platform, cache export, secrets, SSH, several images in parallel |
| `cli` | plain `docker build` and `docker push` | you want the simplest thing, or buildx isn't installed (Podman's `docker` alias works too) |
| `docker` | the Docker Engine API (docker-py) | no `docker` command at all, only a socket |
| `auto` | the first one available: `bake`, then `cli`, then `docker` | you don't want to think about it |

**Why bake is the default.** `docker buildx bake` is BuildKit's build
command for a file that describes the images. It's what `docker build` runs
underneath on current Docker anyway, plus the parts a release needs:
images for several platforms in one build (`linux/amd64` and `linux/arm64`),
a cache you can export to CI (`cache_to = ["type=gha"]`), build secrets that
never land in a layer, and an exact image digest. It also leaves
`target/docker-bake.json` behind, so you can see and rerun exactly what was
built with `docker buildx bake -f target/docker-bake.json`.

A `context` outside the package (`context = "../.."` in a monorepo) is
passed to bake with `--allow=fs.read=<folder>`, since buildx 0.19 and later
refuse to read outside the working folder without it. Add the same flag if
you rerun the bake file by hand.

**When plain `docker build` is enough.** One platform, no cache export, and
you'd rather read a familiar command in the logs: set `builder = "cli"`.
dockwriter runs `docker build -t ... -f ... --build-arg ... --label ...`
and `docker push` for each tag. If you use a feature it can't do (two
platforms, `cache_to`), `dockwriter plan` tells you before anything runs.

A single-platform image is loaded into your local Docker. With bake, a
multi-platform image stays in the build cache until `publish` pushes it.
Run `dockwriter plugins` to see the builders available, including ones from
plugins.

Images get `org.opencontainers.image.*` labels (title, version, git revision,
created) unless `oci_labels = false`; add your own with `labels`.

Registry credentials come from `DOCKWRITER_REGISTRY_USERNAME` /
`DOCKWRITER_REGISTRY_PASSWORD` (or `CI_REGISTRY_USER` / `CI_REGISTRY_PASSWORD`).
With bake and cli, dockwriter runs `docker login` with them (password on stdin);
without them, your existing `docker login` is used.

For CI, `dockwriter bakefile --all -o docker-bake.json` writes one bake file
with a target per package, so `docker buildx bake` can build all images in
parallel.
