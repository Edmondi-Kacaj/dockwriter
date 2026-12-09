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
from dockwriter.cli.console import ConsoleReporter
from dockwriter.core.errors import DockwriterError
from dockwriter.core.phases import Phase
from dockwriter.reporting import Reporter

if TYPE_CHECKING:
    from dockwriter.cli.app import App


class RunCommand(Command):
    name = "run"
    help = "Run lifecycle phases"
    description = (
        "Run lifecycle phases. A phase also runs every phase before it "
        "('publish' runs validate, render, build, package, publish). "
        "Use --only to run exactly the listed phases."
    )
    takes_phases = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        add_phase_args(parser, phases=self.takes_phases)
        add_package_args(parser)
        add_property_args(parser)
        g = parser.add_argument_group("run")
        g.add_argument("--no-clean", action="store_true", help="Keep the existing target/ dir")
        g.add_argument("--dry-run", action="store_true", help="Run without side effects")
        g.add_argument(
            "-k",
            "--keep-going",
            action="store_true",
            help="If a package fails, still build the ones that don't depend on it",
        )
        add_json_arg(parser)

    def phases(self, args: argparse.Namespace) -> list[str]:
        return list(args.phases)

    def run(self, args: argparse.Namespace, app: App) -> int:
        options = run_options(args, self.phases(args))
        reporter = ConsoleReporter(app.console) if app.console.verbosity >= 0 else Reporter()
        try:
            result = app.engine().run(app.directory, options, reporter)
        except DockwriterError as exc:
            if args.json and exc.result is not None:
                app.console.json(exc.result.to_dict())
            raise
        if args.json:
            app.console.json(result.to_dict())
        return 0


class PhaseCommand(RunCommand):
    """``dockwriter build`` = ``dockwriter run build``."""

    takes_phases = False

    def __init__(self, phase: Phase) -> None:
        self.phase = phase
        self.name = phase.value
        upto = Phase.up_to(phase)
        self.help = f"Run {phase.value}" + (
            f" (after {', '.join(p.value for p in upto[:-1])})" if len(upto) > 1 else ""
        )
        self.description = (
            f"Same as 'dockwriter run {phase.value}'. Runs the phases up to and "
            f"including {phase.value}, unless --only."
        )

    def phases(self, args: argparse.Namespace) -> list[str]:
        return [self.phase.value]
