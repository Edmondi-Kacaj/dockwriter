# Where to publish: registries

dockwriter publishes two kinds of things: **container images** (`registry.push`)
and **Python packages** (`python.publish`). Neither has to go to Docker Hub or
PyPI. Most teams keep both next to their code, on the same platform as their
Git repository and CI.

## Container images

An image's name says where it lives: `<registry host>/<path>:<tag>`. In
dockwriter that is `[registry] url` + `[docker] image_name` + each tag:

```toml
[tool.dockwriter.docker]
enabled = true
image_name = "acme/payments"
tags = ["${project.version}", "${git.short_commit}"]

[tool.dockwriter.registry]
enabled = true
url = "ghcr.io/your-org"        # -> ghcr.io/your-org/acme/payments:3.0.2
```

Credentials never go in the file. dockwriter reads
`DOCKWRITER_REGISTRY_USERNAME` and `DOCKWRITER_REGISTRY_PASSWORD` (rename them
with `username_env` / `password_env`), falls back to GitLab's
`CI_REGISTRY_USER` / `CI_REGISTRY_PASSWORD`, and otherwise uses whatever
`docker login` you already did.

| Registry | `url` | Log in with | Good for |
|---|---|---|---|
| GitHub Container Registry | `ghcr.io/<owner>` | your GitHub user + `GITHUB_TOKEN` (CI, with `packages: write`) or a token with `write:packages` | code on GitHub; free for public images |
| GitLab Container Registry | `registry.gitlab.com/<group>/<project>` | `CI_REGISTRY_USER` / `CI_REGISTRY_PASSWORD` (automatic in GitLab CI) | code on GitLab; self-hosted GitLab too |
| Docker Hub | `docker.io/<user>` (or just `<user>`) | user + access token | public images everyone can `docker pull`; anonymous pulls are rate-limited |
| Amazon ECR | `<account>.dkr.ecr.<region>.amazonaws.com` | user `AWS`, password from `aws ecr get-login-password` | running on AWS (ECS, EKS) |
| Google Artifact Registry | `<region>-docker.pkg.dev/<project>/<repo>` | user `oauth2accesstoken`, password from `gcloud auth print-access-token` | running on Google Cloud (Cloud Run, GKE) |
| Azure Container Registry | `<name>.azurecr.io` | a service principal or `az acr login` | running on Azure |
| Quay.io | `quay.io/<org>` | a robot account | Red Hat / OpenShift users |
| Harbor, Nexus, Artifactory, Gitea, Forgejo | your server | its user or robot account | self-hosted, air-gapped, company-wide |

On GitHub, add the label `org.opencontainers.image.source` with the repository
URL; ghcr.io then links the image to the repository and gives it the same
visibility and permissions:

```toml
[tool.dockwriter.docker]
labels = { "org.opencontainers.image.source" = "https://github.com/your-org/acme" }
```

### Switching registries without editing every package

Put the registry in a workspace property and point every package at it.
Then a profile or a flag moves all images at once:

```toml
# root pyproject.toml
[tool.dockwriter.workspace]
properties = { image_registry = "ghcr.io/your-org" }

[tool.dockwriter.workspace.profiles.gitlab]
properties = { image_registry = "registry.gitlab.com/your-group" }

# each service
[tool.dockwriter.registry]
enabled = true
url = "${image_registry}"
```

```bash
dockwriter publish --all                  # ghcr.io
dockwriter publish --all -P gitlab        # GitLab
dockwriter publish --all --set image_registry=quay.io/acme
```

### The compose file follows

The compose file always uses the images of the build, so it points at the same
registry, and after `publish` at exact digests:

```yaml
# deploy/target/compose.yaml after `dockwriter publish --all`
services:
  payments:
    image: ghcr.io/your-org/acme/payments@sha256:4f1c...
```

On the server, `docker login ghcr.io` once (for private images) and
`docker compose up -d`. See [Docker Compose](compose.md).

## Python packages

Libraries other projects install go to a package index. PyPI is for open
source; for private code, use your Git platform's package registry or a
company proxy.

```toml
[tool.dockwriter.python]
build = true
publish = true
publish_url = "${python_index}"    # the upload URL; ${...} works
username_env = "PYPI_USERNAME"
password_env = "PYPI_PASSWORD"     # a token without a username also works
```

| Index | Upload URL (`publish_url`) | Credentials |
|---|---|---|
| PyPI | leave it out | a PyPI API token (`password_env` only), or trusted publishing in CI |
| TestPyPI | `https://test.pypi.org/legacy/` | a TestPyPI token |
| GitLab package registry | `https://gitlab.com/api/v4/projects/<id>/packages/pypi` | in GitLab CI: `gitlab-ci-token` + `$CI_JOB_TOKEN`; elsewhere a deploy token with `write_package_registry` |
| AWS CodeArtifact | `https://<domain>-<account>.d.codeartifact.<region>.amazonaws.com/pypi/<repo>/` | user `aws`, password from `aws codeartifact get-authorization-token` |
| Google Artifact Registry | `https://<region>-python.pkg.dev/<project>/<repo>/` | user `oauth2accesstoken` + an access token |
| Azure Artifacts | `https://pkgs.dev.azure.com/<org>/_packaging/<feed>/pypi/upload/` | a personal access token |
| Artifactory, Nexus, devpi, Gemfury | your server's PyPI upload URL | its user and token |

GitHub Packages has no Python registry. With code on GitHub, the usual
choices are PyPI, a GitLab project used only as a package registry, or one of
the cloud registries above.

Installing from a private index (add `/simple` to the GitLab URL):

```bash
uv add acme-money --index https://gitlab.com/api/v4/projects/12345678/packages/pypi/simple
```

## A complete example

[`examples/registries`](../examples.md#registries) publishes a library to
the GitLab package registry and two images to ghcr.io, writes a compose file
that pulls them from there, and has ready-made CI files for GitHub Actions
and GitLab CI.
