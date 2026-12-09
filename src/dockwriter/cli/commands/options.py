"""Options shared by several commands."""

from __future__ import annotations

import argparse

from dockwriter.core.errors import ConfigError
from dockwriter.core.phases import Phase
from dockwriter.engine import RunOptions


def parse_key_values(items: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for pair in items or []:
        if "=" not in pair:
            raise ConfigError(f"Expected key=value in --set, got '{pair}'")
        key, value = pair.split("=", 1)
        out[key.strip()] = value
    return out


def add_package_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("packages")
    g.add_argument(
        "-p", "--package", action="append", dest="packages", default=[], help="Package (repeatable)"
    )
    g.add_argument("--all", action="store_true", dest="all_packages", help="Every package")


def add_phase_args(p: argparse.ArgumentParser, *, phases: bool = True) -> None:
    if phases:
        p.add_argument(
            "phases", nargs="*", metavar="phase", help=f"{', '.join(x.value for x in Phase)}"
        )
    p.add_argument("--only", action="store_true", help="Run only the listed phases")
    p.add_argument(
        "--skip",
        action="append",
        default=[],
        metavar="STEP",
        help="Skip steps by name or glob, e.g. 'docker.*' (repeatable)",
    )
    p.add_argument("--no-tests", action="store_true", help="Skip python.test")
    p.add_argument("--no-lint", action="store_true", help="Skip python.lint and python.typecheck")


def skipped_steps(args: argparse.Namespace) -> list[str]:
    """--skip plus the shortcuts --no-tests and --no-lint."""
    skip = list(getattr(args, "skip", []))
    if getattr(args, "no_tests", False):
        skip.append("python.test")
    if getattr(args, "no_lint", False):
        skip += ["python.lint", "python.typecheck"]
    return skip


def add_property_args(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--set", action="append", dest="set_vars", metavar="KEY=VALUE", help="Set a property"
    )
    p.add_argument("--version", dest="version_override", help="Override the project version")
    p.add_argument(
        "-P",
        "--profile",
        action="append",
        dest="profiles",
        default=[],
        metavar="NAME",
        help="Use a profile's properties and skips, e.g. -P prod (repeatable)",
    )


def add_json_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument("--json", action="store_true", help="Print the result as JSON on stdout")


def run_options(args: argparse.Namespace, phases: list[str] | None = None) -> RunOptions:
    return RunOptions(
        phases=phases if phases is not None else list(getattr(args, "phases", [])),
        packages=list(getattr(args, "packages", [])),
        all_packages=getattr(args, "all_packages", False),
        only=getattr(args, "only", False),
        skip=skipped_steps(args),
        properties=parse_key_values(getattr(args, "set_vars", None)),
        version=getattr(args, "version_override", None),
        clean=not getattr(args, "no_clean", False),
        dry_run=getattr(args, "dry_run", False),
        keep_going=getattr(args, "keep_going", False),
        profiles=list(getattr(args, "profiles", [])),
    )
