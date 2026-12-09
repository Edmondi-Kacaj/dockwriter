from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

from dockwriter.cli.command import Command
from dockwriter.cli.commands.options import add_json_arg, run_options
from dockwriter.core.errors import DockwriterError

if TYPE_CHECKING:
    from dockwriter.cli.app import App


class PluginsCommand(Command):
    name = "plugins"
    help = "List loaded plugins and what they add"
    description = (
        "List installed plugins and the workspace's local plugins. With -p, "
        "also that package's own plugins and hook files."
    )

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("-p", "--package", help="Include this package's own plugins")
        add_json_arg(parser)

    def run(self, args: argparse.Namespace, app: App) -> int:
        engine = app.engine()
        registry = engine.registry
        try:
            workspace = engine.load_workspace(app.directory, run_options(args, []))
        except DockwriterError as exc:
            if args.package:
                raise
            app.console.detail(f"(no workspace here: {exc})")
        else:
            if args.package:
                package = workspace.select([args.package])[-1]
                registry = engine.package_registry(package, workspace)
        records = list(registry.plugins.values())
        if args.json:
            app.console.json([r.to_dict() for r in records])
        else:
            for record in records:
                app.console.out(record.describe())
        return 0
