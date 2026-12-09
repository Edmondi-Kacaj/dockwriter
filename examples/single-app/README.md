# Example: one app

A small HTTP service with tests, ruff, a Dockerfile and a compose file.

```bash
cd examples/single-app
dockwriter plan build    # what will run
dockwriter build         # ruff, pytest, docker image, target/compose.yaml
docker compose -f target/compose.yaml up
curl localhost:8000      # hello, world!
```

All the dockwriter config is at the end of `pyproject.toml`.
