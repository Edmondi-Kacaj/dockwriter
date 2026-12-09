"""Plugins: everything dockwriter does comes from a plugin.

A plugin is a ``Plugin`` class (or a module, or a ``register(registry)``
function) that adds providers, operations, info providers and hooks. Sources,
loaded in this order:

1. Installed packages, through the ``dockwriter.plugins`` entry point (the
   built-in plugins come in this way too).
2. The workspace root: ``plugins = [...]`` and the hook files.
3. The package: ``plugins = [...]`` and the hook files.
"""

from dockwriter.plugins.base import Plugin, PluginRecord
from dockwriter.plugins.loader import ENTRY_POINT_GROUP, install, load_local, resolve_spec

__all__ = [
    "ENTRY_POINT_GROUP",
    "Plugin",
    "PluginRecord",
    "install",
    "load_local",
    "resolve_spec",
]
