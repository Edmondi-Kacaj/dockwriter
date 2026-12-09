"""Terminal output: colors, and a ``Reporter`` that prints build progress."""

from __future__ import annotations

import json
import os
import sys
from typing import TYPE_CHECKING, Any, TextIO

from dockwriter.reporting import Reporter
from dockwriter.results import Status

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext
    from dockwriter.results import PackageResult, RunResult, StepResult
    from dockwriter.steps.base import Step
    from dockwriter.steps.plan import Plan
    from dockwriter.workspace.package import Package

_CODES = {"bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33", "cyan": "36"}


def use_color(stream: TextIO, mode: str = "auto") -> bool:
    """``always``/``never``, or ``auto``: a terminal, unless ``NO_COLOR`` is set
    (``FORCE_COLOR`` forces it on)."""
    if mode != "auto":
        return mode == "always"
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return hasattr(stream, "isatty") and stream.isatty()


def format_duration(seconds: float) -> str:
    if seconds < 10:
        return f"{seconds:.2f}s"
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes}m {secs:02d}s"


class Console:
    """Results go to ``stdout``; progress, warnings and errors to ``stderr``."""

    def __init__(
        self,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        *,
        color: str = "auto",
        verbosity: int = 0,
    ) -> None:
        self.stdout = stdout or sys.stdout
        self.stderr = stderr or sys.stderr
        self.color = use_color(self.stderr, color)
        self.verbosity = verbosity
        """-1 quiet, 0 normal, 1+ verbose."""

    def style(self, text: str, *styles: str) -> str:
        if not self.color or not styles:
            return text
        codes = ";".join(_CODES[s] for s in styles)
        return f"\033[{codes}m{text}\033[0m"

    def out(self, text: str = "") -> None:
        print(text, file=self.stdout)

    def json(self, data: Any) -> None:
        print(json.dumps(data, indent=2, default=str), file=self.stdout)

    def info(self, text: str) -> None:
        if self.verbosity >= 0:
            print(text, file=self.stderr, flush=True)

    def detail(self, text: str) -> None:
        if self.verbosity >= 1:
            print(self.style(text, "dim"), file=self.stderr, flush=True)

    def error(self, text: str) -> None:
        print(f"{self.style('error:', 'bold', 'red')} {text}", file=self.stderr)


class ConsoleReporter(Reporter):
    """Prints build progress::

    ▸ api 1.2.0
      ✓ validate  core.check-config  0.01s
      ✓ build     docker.build       12.3s
    ✓ api  12.4s
        docker-image  ghcr.io/acme/api:1.2.0
    """

    def __init__(self, console: Console) -> None:
        self.console = console
        self._packages = 0

    def run_started(self, packages: list[Package]) -> None:
        self._packages = len(packages)
        if len(packages) > 1:
            names = ", ".join(p.name for p in packages)
            self.console.info(self.console.style(f"Building {names}", "bold"))

    def package_started(self, ctx: BuildContext, plan: Plan) -> None:
        c = self.console
        dry = c.style(" (dry run)", "yellow") if ctx.dry_run else ""
        c.info(f"{c.style('▸', 'cyan')} {c.style(ctx.name, 'bold')} {ctx.version}{dry}")
        c.detail(f"  target: {ctx.paths.target}")

    def step_started(self, ctx: BuildContext, step: Step) -> None:
        self.console.detail(f"  … {step.phase.value:<9} {step.name}")

    def step_finished(self, ctx: BuildContext, step: Step, result: StepResult) -> None:
        c = self.console
        ok = result.status is Status.OK
        mark = c.style("✓", "green") if ok else c.style("✗", "red")
        timing = c.style(format_duration(result.duration), "dim")
        c.info(f"  {mark} {step.phase.value:<9} {step.name}  {timing}")

    def package_finished(self, result: PackageResult) -> None:
        c = self.console
        timing = c.style(format_duration(result.duration), "dim")
        if result.status is Status.SKIPPED:
            c.info(
                f"{c.style('-', 'yellow')} {c.style(result.name, 'bold')} skipped: {result.reason}"
            )
        elif result.status is Status.FAILED:
            c.info(f"{c.style('✗', 'red')} {c.style(result.name, 'bold')} failed  {timing}")
            if self._packages > 1 and result.error:
                c.info(f"    {c.style(result.error, 'red')}")
        else:
            c.info(f"{c.style('✓', 'green')} {c.style(result.name, 'bold')}  {timing}")
            artifacts = result.context.artifacts.all() if result.context else []
            for artifact in artifacts:
                c.info(f"    {c.style(artifact.kind, 'dim')}  {artifact}")

    def run_finished(self, result: RunResult) -> None:
        if self._packages < 2:
            return
        counts: dict[Status, int] = {}
        for package in result.packages.values():
            counts[package.status] = counts.get(package.status, 0) + 1
        parts = [f"{n} {status.value}" for status, n in counts.items()]
        line = f"{', '.join(parts)} in {format_duration(result.duration)}"
        self.console.info(self.console.style(line, "bold"))
