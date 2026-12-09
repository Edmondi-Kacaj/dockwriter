# Example: uv workspace with two services

- `services/api` and `services/worker` each build an image.
- `deploy/` isn't Python: it only writes the compose file for the stack and a
  release zip.
- The root sets the registry for every package.

```bash
cd examples/uv-monorepo
dockwriter packages              # api, worker, deploy, in build order
dockwriter plan build --all
dockwriter build --all           # tests, images, deploy/target/compose.yaml
docker compose -f deploy/target/compose.yaml up
```

`dockwriter build -p api` builds one service. Run from inside
`services/worker` and you build the worker.
