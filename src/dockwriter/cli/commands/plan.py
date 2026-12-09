from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

from dockwriter.cli.command import Command
from dockwriter.cli.commands.options import (
    add_json_arg,
    add_package_args,
    add_phase_args,
    add_property_args,
    run_options,
)

if TYPE_CHECKING:
    from dockwriter.cli.app import App


class PlanCommand(Command):
    name = "plan"
    help = "Show the steps that would run, without running them"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        add_phase_args(parser)
        add_package_args(parser)
        add_property_args(parser)
        parser.add_argument("--all-steps", action="store_true", help="Also list disabled steps")
        add_json_arg(parser)

    def run(self, args: argparse.Namespace, app: App) -> int:
        plans = app.engine().plan(app.directory, run_options(args))
        if args.json:
            app.console.json([p.to_dict() for p in plans])
        else:
            for plan in plans:
                app.console.out(plan.describe(verbose=args.all_steps))
        return 0
