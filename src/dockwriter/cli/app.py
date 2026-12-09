from __future__ import annotations

import argparse
import logging
import sys
import traceback
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import TextIO

from dockwriter.cli.console import Console
from dockwriter.core.errors import DockwriterError
from dockwriter.core.phases import Phase
from dockwriter.engine import Engine
from dockwriter.registry import Registry

EXIT_OK = 0
EXIT_FAILED = 1
"""A step or package failed."""
EXIT_USAGE = 2
"""Invalid config, impossible plan, or bad command line."""
EXIT_INTERRUPTED = 130


def tool_version() -> str:
    try:
        return version("dockwriter")
    except PackageNotFoundError:  # running from a source tree
        return "unknown"


def _global_options(*, suppress: bool) -> argparse.ArgumentParser:
    """Options accepted before and after the subcommand. Subcommand copies use
    SUPPRESS defaults so they don't overwrite values given before it."""

    def default(value: object) -> object:
        return argparse.SUPPRESS if suppress else value

    p = argparse.ArgumentParser(add_help=False)
    g = p.add_argument_group("global options")
    g.add_argument(
        "-C",
        "--directory",
        type=Path,
        default=default(None),
        help="Run as if started in this folder",
    )
    g.add_argument(
        "-v", "--verbose", action="count", default=default(0), help="More output (-vv: debug)"
    )
    g.add_argument("-q", "--quiet", action="store_true", default=default(False), help="Only errors")
    g.add_argument(
        "--debug", action="store_true", default=default(False), help="Show tracebacks on errors"
    )
    g.add_argument(
        "--color",
        choices=["auto", "always", "never"],
        default=default("auto"),
        help="Colored output (default: auto)",
    )
    return p


class App:
    """The ``dockwriter`` command line.

    Commands come from the registry (plugins), so ``App(registry)`` with a
    custom registry gives a custom CLI.
    """

    def __init__(
        self,
        registry: Registry | None = None,
        *,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
    ) -> None:
        self.registry = registry if registry is not None else Registry.with_plugins()
        self.stdout = stdout
        self.stderr = stderr
        self.console = Console(stdout, stderr)
        self.directory = Path.cwd()
        self.debug = False

    def engine(self) -> Engine:
        return Engine(self.registry)

    def build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="dockwriter",
            description="Maven-style build lifecycle for Python projects and Docker images.",
            epilog=(
                f"Phases: {', '.join(p.value for p in Phase)}. "
                "'dockwriter build' is short for 'dockwriter run build'."
            ),
            parents=[_global_options(suppress=False)],
        )
        parser.add_argument("--version", action="version", version=f"dockwriter {tool_version()}")
        sub = parser.add_subparsers(dest="command", metavar="<command>", required=True)
        shared = _global_options(suppress=True)
        for command in self.registry.commands.values():
            cmd_parser = sub.add_parser(
                command.name,
                help=command.help,
                description=command.description or command.help,
                parents=[shared],
            )
            command.add_arguments(cmd_parser)
            cmd_parser.set_defaults(_command=command)
        return parser

    def configure(self, args: argparse.Namespace) -> None:
        verbosity = -1 if args.quiet else args.verbose
        self.console = Console(self.stdout, self.stderr, color=args.color, verbosity=verbosity)
        self.debug = args.debug
        self.directory = (args.directory or Path.cwd()).resolve()
        level = (
            logging.DEBUG
            if args.verbose >= 2
            else logging.INFO
            if args.verbose
            else logging.WARNING
        )
        logging.basicConfig(level=logging.WARNING, format="%(message)s", stream=self.console.stderr)
        logging.getLogger("dockwriter").setLevel(level)

    def main(self, argv: list[str] | None = None) -> int:
        """Parse ``argv`` and run the command. Returns the exit code."""
        try:
            args = self.build_parser().parse_args(argv)
        except SystemExit as exc:  # --help, --version, usage errors
            return int(exc.code or 0) if isinstance(exc.code, int | None) else EXIT_USAGE
        self.configure(args)
        if not self.directory.is_dir():
            self.console.error(f"No such directory: {self.directory}")
            return EXIT_USAGE
        try:
            return args._command.run(args, self)  # type: ignore[no-any-return]
        except DockwriterError as exc:
            if self.debug:
                traceback.print_exc(file=self.console.stderr)
            self.console.error(str(exc))
            return exc.exit_code
        except KeyboardInterrupt:
            self.console.error("interrupted")
            return EXIT_INTERRUPTED


def main(argv: list[str] | None = None) -> int:
    """The ``dockwriter`` script."""
    try:
        registry = Registry.with_plugins()
    except DockwriterError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    return App(registry).main(argv if argv is not None else sys.argv[1:])
