# A frontend (or any non-Python folder)

A folder with a `dockwriter.toml` is a package even without Python. Shell
steps run its own tools, and the image is built like any other.

```toml
# web/dockwriter.toml
[package]
name = "web"
version = "2.3.0"

[[dockwriter.steps]]
name = "web.install"
phase = "validate"
run = "npm ci"

[[dockwriter.steps]]
name = "web.test"
phase = "build"
run = "npm test"
order = 10              # before the image build (order 40)

[dockwriter.docker]
enabled = true
tags = ["${project.version}"]
```

A compose package can then run it next to the Python services:

```toml
[dockwriter]
depends_on = ["api", "web"]

[dockwriter.compose]
enabled = true
```
