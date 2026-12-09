from __future__ import annotations

import argparse
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dockwriter.cli.app import App


class Command(ABC):
    """One ``dockwriter <name>`` subcommand.

    Subclass it, set ``name`` and ``help``, add options in
    ``add_arguments()`` and do the work in ``run()``. Register it in a
    plugin's ``commands``::

        class HelloCommand(Command):
            name = "hello"
            help = "Say hello"

            def run(self, args, app):
                app.console.out(f"hello from {app.directory}")
                return 0
    """

    name: str
    help: str = ""
    description: str = ""
    """Longer text for ``dockwriter <name> --help``. Defaults to ``help``."""

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:  # noqa: B027
        """Add this command's options."""

    @abstractmethod
    def run(self, args: argparse.Namespace, app: App) -> int:
        """Do the work and return the exit code. Raise ``DockwriterError`` for
        expected failures; the app prints them and exits with their code."""
