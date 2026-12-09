# Plugins

Everything dockwriter does comes from a plugin, the built-in features
included. `dockwriter plugins` lists them (`-p <package>` adds that package's
own).

A plugin is a `Plugin` class that declares what it adds:

```python
# build/notify.py
from dockwriter import Phase, Plugin, Provider, Step
from dockwriter.hooks import after

class SlackStep(Step):
    name = "notify.slack"
    phase = Phase.PUBLISH
    after = ("registry.push",)

    def run(self, ctx):
        ...  # post ctx.properties["image.pinned_ref"]

class NotifyProvider(Provider):
    name = "notify"

    def steps(self, ctx):
        return [SlackStep(self)]

@after("publish")
def done(event):
    print("published", event.ctx.name)

class NotifyPlugin(Plugin):
    name = "notify"
    providers = (NotifyProvider,)
    hooks = (done,)
```

Load it from where it lives:

```toml
[tool.dockwriter]
plugins = [
    "plugins/notify.py",          # a file (relative to the package)
    "plugins/",                   # every .py in a folder (not _*.py)
    "acme_build.notify:NotifyPlugin",  # an importable module
]
```

Plugins listed in a package apply to that package. Plugins in
`[tool.dockwriter.workspace] plugins` at the root apply to every package. To
publish a plugin, add an entry point to its `pyproject.toml`:

```toml
[project.entry-points."dockwriter.plugins"]
notify = "acme_build.notify:NotifyPlugin"
```

A plugin can also be a module with hook functions and/or a
`register(registry)` function; hook files are exactly that.

Installed plugins can add CLI commands too: subclass
`dockwriter.cli.Command` and list it in the plugin's `commands`. Plugins
can also add template engines (`template_engines`, subclasses of
`dockwriter.templating.TemplateEngine`) and Jinja filters
(`template_filters = {"slug": slugify}`), and image builders
(`image_builders`, subclasses of `dockwriter.providers.docker.ImageBuilder`,
for example for Podman or kaniko).

## A complete example

[`examples/custom-plugins`](../examples.md#custom-plugins) has a local plugin
with two steps (one with its own config section), a file operation, a Jinja
filter and a hook, plus package hooks and shell steps, all built in CI.
