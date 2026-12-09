"""Built-in providers. The built-in plugins (``dockwriter.plugins.builtin``)
register them, exactly like a third-party plugin would."""

from dockwriter.providers.base import ConfiguredProvider, Provider

__all__ = ["ConfiguredProvider", "Provider"]
