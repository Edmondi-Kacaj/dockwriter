# Example: private registries

A uv monorepo that publishes to registries other than PyPI and Docker Hub:

| Package | Builds | Published to |
|---|---|---|
| `libs/acme-money` | a wheel | the **GitLab package registry** (a private PyPI) |
| `services/payments` | an image | the **GitHub Container Registry** (`ghcr.io`) |
| `services/notifier` | an image | `ghcr.io` |
| `deploy` | `compose.yaml` | a release zip; the compose file pulls the images from `ghcr.io` |

```bash
cd examples/registries
uv sync --all-packages
dockwriter build --all                 # tests, wheel, images, compose.yaml
dockwriter properties -p deploy 'images.*'
cat deploy/target/compose.yaml         # image: ghcr.io/your-org/acme/payments:3.0.2
```

To publish (normally from CI, see `ci/`):

```bash
export DOCKWRITER_REGISTRY_USERNAME=<github user>  DOCKWRITER_REGISTRY_PASSWORD=<token with write:packages>
export PYPI_USERNAME=<gitlab deploy token user>    PYPI_PASSWORD=<deploy token>
dockwriter publish --all
cat deploy/target/compose.yaml         # image: ghcr.io/your-org/acme/payments@sha256:...
```

Where things go is three properties in the root `pyproject.toml`, so moving
to another registry is one line, a profile, or a flag:

```bash
dockwriter publish --all -P gitlab     # images to registry.gitlab.com/your-group/acme/... instead
dockwriter publish --all -P aws        # images to Amazon ECR
dockwriter publish --all --set image_registry=quay.io/acme
```

Other teams install the library from GitLab with:

```bash
uv add acme-money --index https://gitlab.com/api/v4/projects/12345678/packages/pypi/simple
```

| File | What it shows |
|---|---|
| `pyproject.toml` | registry URLs as workspace properties, one profile per registry |
| `libs/acme-money/pyproject.toml` | `publish_url`, `username_env`, `password_env` for a private index |
| `services/*/pyproject.toml` | `[registry] url`, the `org.opencontainers.image.source` label ghcr.io uses |
| `deploy/compose.yaml` | `x-dockwriter-package`, pinned to digests after publish |
| `ci/github-actions.yml` | `GITHUB_TOKEN` for ghcr.io, a GitLab deploy token for the wheel |
| `ci/gitlab-ci.yml` | all on GitLab, no secrets: wheel to the package registry, images to the container registry, release zip, a GitLab release |

Replace `your-org` and the GitLab project id `12345678` with your own.
