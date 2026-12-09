# One app, one image

A web service with tests, ruff and a Dockerfile. The full project is in
[`examples/single-app`](https://github.com/Edmondi-Kacaj/dockwriter/tree/main/examples/single-app).

```toml
# pyproject.toml
[project]
name = "hello"
version = "0.1.0"

[tool.uv]
package = true

[tool.ruff]
line-length = 100

[tool.dockwriter.docker]
enabled = true
tags = ["${project.version}", "latest"]

[tool.dockwriter.registry]
enabled = true
url = "ghcr.io/your-org"

[tool.dockwriter.compose]
enabled = true

[tool.dockwriter.compose.services.hello]
ports = ["8000:8000"]
environment = { GREETING = "${GREETING:-hello}" }
```

```bash
dockwriter build     # uv run ruff check . -> uv run pytest -> image -> target/compose.yaml
docker compose -f target/compose.yaml up
dockwriter publish   # push ghcr.io/your-org/hello:0.1.0 and :latest
```

`${GREETING:-hello}` isn't a dockwriter property, so it's left for compose to
fill in when the stack starts.

## In CI

```yaml
# .github/workflows/build.yml
jobs:
  build:
    runs-on: ubuntu-latest
    permissions: {contents: read, packages: write}
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10.4.2
      - run: uvx dockwriter publish
        env:
          DOCKWRITER_REGISTRY_USERNAME: ${{ github.actor }}
          DOCKWRITER_REGISTRY_PASSWORD: ${{ secrets.GITHUB_TOKEN }}
```
