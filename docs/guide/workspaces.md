# Workspaces and monorepos

One repository can hold many packages: services that build images, libraries,
a frontend, a folder that only writes the compose file. dockwriter finds them,
builds them in the right order, and passes each one the images of the
packages before it.

## Finding packages

- In a **uv workspace** (`[tool.uv.workspace]`), every member with
  dockwriter config is a package.
- Any folder with a **`dockwriter.toml`** is a package, Python or not
  (`[package] name`, and `version` or the root's version).
- Without uv, a **`[tool.dockwriter.workspace]`** section (or
  `[dockwriter.workspace]` in a root `dockwriter.toml`) marks the root.
- A folder that is itself a workspace (an example project, a vendored repo)
  is not searched: it has its own root.

`dockwriter init` at a uv workspace root configures the root and every member.
`dockwriter packages` lists what was found, in build order.

## Choosing what to build

```bash
dockwriter build                  # the package you're in
dockwriter build -p api -p worker # these packages
dockwriter build --all            # everything
dockwriter build --all -k         # keep going past a failed package
```

## Order and shared images

Packages run in `depends_on` order. A package can use the image built by an
earlier one: `${images.api}` in templates and config (hyphens become
underscores: `${images.my_api}`), and its compose file runs it.

```toml
[tool.dockwriter]
depends_on = ["api"]
```

## Settings for every package

The root's `[tool.dockwriter.workspace]` applies to every package:

```toml
[tool.dockwriter.workspace]
skip = ["python.typecheck"]                    # steps to skip everywhere
properties = { registry = "ghcr.io/acme" }     # ${registry} in every package
plugins = ["plugins/"]                         # local plugins for every package
```

See the [uv monorepo recipe](../recipes/uv-monorepo.md) for a complete example.
