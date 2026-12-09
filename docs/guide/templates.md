# Templates and properties

Templates are rendered into `target/` during the `render` phase:

```toml
[tool.dockwriter.templates]
"compose.yaml.j2" = "compose.yaml"            # a file: source -> target/<dest>
"deploy/" = "k8s/"                            # a whole folder
"Dockerfile.tpl" = { dest = "Dockerfile", engine = "jinja" }
```

There are two engines, and plugins can add more:

- **jinja** (Jinja2) for files ending in `.j2`, `.jinja` or `.jinja2`, or
  when chosen with `engine = "jinja"`: conditions, loops, includes, macros
  and filters.
- **simple** for everything else: `${name}` placeholders only. Shell and
  compose syntax such as `${VAR:-default}` is left alone, and `$${name}`
  gives a literal `${name}`.

When a folder is rendered, `.j2` suffixes are dropped from the output names
and binary files are copied as they are.

```jinja
# compose.yaml.j2
services:
{% for name in ["api", "worker"] %}
  {{ name }}:
    image: {{ images.api }}
    environment:
      VERSION: "{{ project.version }}"
      COMMIT: "{{ git.short_commit }}"
      PORT: ${PORT:-8000}          # left for compose
{% endfor %}
```

In Jinja, properties are nested names (`{{ project.version }}`,
`{{ git.branch }}`) and also the flat `props` mapping, for names such as
`{{ props["image.ref"] }}`. Extra filters: `to_json`, `b64encode`,
`b64decode`, `quote`; extra function: `env("NAME", "default")`. Includes
look next to the template, in the package, at the workspace root and in
`search_path`.

Section settings: `engine` (`auto`, `jinja` or `simple`), `strict` and
`search_path`. Unknown names are an error in Jinja templates (with file and
line); set `strict = false` to render them empty. Simple templates follow
`strict_props`. Template syntax is checked when planning, before anything
runs.

## Properties

Available in templates, shell steps, tags and anywhere `${...}` works:

- `project.name`, `project.version`, `project.path`
- `git.branch`, `git.commit`, `git.short_commit`, `git.tag`, `git.dirty`
- `build.timestamp`, `build.date`
- `packages.<name>.name`, `.version`, `.path` for every package of the workspace
- `images.<name>`: the image each package builds (its first tag), known before
  anything is built
- `image.ref`, `image.pinned_ref`, `image.digest` of this package, once built
- `[tool.dockwriter.workspace.properties]` at the root (defaults for every package)
- anything under `[tool.dockwriter.properties]` (nested tables become dotted names)
- the active [profiles](profiles.md) (`-P prod`), and `profiles` (their names)
- environment variables `DOCKWRITER_VAR_<NAME>` (as lower-case `<name>`)
- `--set key=value` on the command line (highest priority)

Names with `-` also get a `_` spelling, so Jinja can read them:
`{{ packages.shop_api.version }}`, `{{ images.shop_api }}`.

Later entries in this list win over earlier ones. `dockwriter properties`
lists them with their sources. Set
`strict_props = true` to fail on unknown `${...}` placeholders.
