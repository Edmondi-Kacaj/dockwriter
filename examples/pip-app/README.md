# Example: plain pip project

No uv, no Poetry: a `requirements.txt`, setuptools and a virtualenv.
dockwriter falls back to the **pip** toolchain and runs tools with the
project's `.venv` python.

```bash
cd examples/pip-app
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt -e .
dockwriter                      # default_phases = ["build"]: tests, then the image
REGISTRY_USER=... REGISTRY_TOKEN=... dockwriter publish
```

What it shows:

- `default_phases`: what plain `dockwriter` runs.
- `test_command`: your own test command, still run through the toolchain.
- A multi-arch image (`platforms`), build args, OCI labels, and a tag with
  the build date (`${build.date}`). Building for two platforms needs a
  buildx builder that supports it (`docker buildx create --use`) or Docker's
  containerd image store.
- A registry login from your own environment variable names.
