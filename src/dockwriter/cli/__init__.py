"""Command line interface.

Every subcommand is a ``Command`` object, registered by a plugin (the
built-in ones by the ``cli`` plugin), so installed plugins can add their own.
"""

from dockwriter.cli.app import App, main
from dockwriter.cli.command import Command

__all__ = ["App", "Command", "main"]
