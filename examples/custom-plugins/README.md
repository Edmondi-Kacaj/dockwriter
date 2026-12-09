# Example: your own plugins, hooks and steps

When the built-in steps aren't enough. Everything here is in this folder; no
package to install.

```bash
cd examples/custom-plugins
dockwriter plugins -p greeter-service   # shows "acme" next to the built-ins
dockwriter plan package
dockwriter package
ls target                                 # version.json, BUILD_INFO, RELEASE.md
cat target/dist/SHA256SUMS
```

| What | Where | Kind |
|---|---|---|
| `acme.version-file` writes `target/version.json` | `plugins/acme.py` | a `Step`, with its own config section `[tool.dockwriter.version_file]` |
| `acme.checksums` writes `target/dist/SHA256SUMS` | `plugins/acme.py` | a `Step` ordered `after` the zip and wheel |
| `type = "write"` in `[[tool.dockwriter.ops]]` | `plugins/acme.py` | an `Operation` |
| `{{ (project.name ~ " " ~ project.version) \| slug }}` in a template | `plugins/acme.py` | a Jinja filter |
| post to a webhook after publish | `plugins/acme.py` | a hook inside the plugin |
| fail when CHANGELOG.md lacks the version | `dockwriter_hooks.py` | a `before` hook |
| warn about slow steps | `dockwriter_hooks.py` | an `around` hook on every step |
| lint also checks formatting | `pyproject.toml` | a shell step with `override = true` |
| `compile` before the tests | `pyproject.toml` | a new shell step |

A plugin can also add CLI commands (`commands = (MyCommand,)`), template
engines and image builders, but commands only appear for plugins that are
installed with an entry point, because the command line is built before the
project is read.
