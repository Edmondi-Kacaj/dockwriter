from __future__ import annotations

import argparse
import fnmatch
from typing import TYPE_CHECKING

from dockwriter.cli.command import Command
from dockwriter.cli.commands.options import add_json_arg, add_property_args, run_options

if TYPE_CHECKING:
    from dockwriter.cli.app import App


class PropertiesCommand(Command):
    name = "properties"
    help = "Show a package's properties and where each one comes from"
    description = (
        "Show the properties available as ${...} in templates and steps, with "
        "their source (info, upstream, workspace, config, env, cli). Values set "
        "while running, such as image.ref, are not shown."
    )

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("names", nargs="*", help="Only these names (globs allowed)")
        parser.add_argument("-p", "--package", help="Package (default: the current one)")
        add_property_args(parser)
        add_json_arg(parser)

    def run(self, args: argparse.Namespace, app: App) -> int:
        values = app.engine().properties(app.directory, args.package, run_options(args, []))
        if args.names:
            values = {
                k: v
                for k, v in values.items()
                if any(fnmatch.fnmatchcase(k, n) for n in args.names)
            }
        if args.json:
            app.console.json({k: {"value": v.value, "source": v.source} for k, v in values.items()})
            return 0
        c = app.console
        width = max((len(k) for k in values), default=0)
        for key, value in values.items():
            c.out(f"{key:<{width}} = {value.value}  {c.style('(' + value.source + ')', 'dim')}")
        return 0
