# uv monorepo with a compose stack

Two services that build images, and a `deploy` folder that writes the compose
file for the stack. The full project is in
[`examples/uv-monorepo`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples/uv-monorepo).

```text
pyproject.toml            uv workspace + [tool.dockwriter.workspace]
services/api/             pyproject.toml, Dockerfile, tests/
services/worker/          pyproject.toml, Dockerfile, tests/  (depends_on api)
deploy/dockwriter.toml    compose file + release zip
```

```toml
# pyproject.toml (root)
[tool.uv.workspace]
members = ["services/*"]

[tool.ruff]                 # shared by every service
line-length = 100

[tool.dockwriter.workspace]
properties = { registry = "ghcr.io/your-org" }
```

```toml
# services/api/pyproject.toml
[tool.dockwriter.docker]
enabled = true
tags = ["${project.version}", "latest"]

[tool.dockwriter.registry]
url = "${registry}"
```

```toml
# deploy/dockwriter.toml
[package]
name = "deploy"

[dockwriter]
depends_on = ["api", "worker"]

[dockwriter.compose]
enabled = true

[dockwriter.compose.services.api]
ports = ["8000:8000"]

[dockwriter.compose.services.redis]
image = "redis:8-alpine"

[dockwriter.package.zip]
enabled = true
pin_image_ref = true
```

```bash
dockwriter packages          # api, worker, deploy (build order)
dockwriter build --all       # per service: lint, tests, image; then the compose file
dockwriter build -p api      # just one
dockwriter publish --all     # push both images; the compose file and zip get digests
```

After `publish`, `deploy/target/compose.yaml` runs
`ghcr.io/your-org/api@sha256:...`: exactly what was pushed, even if a tag
moves later.
