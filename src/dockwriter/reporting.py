"""Progress events. The engine calls a ``Reporter`` as a run goes on; the CLI
prints them, and API users can pass their own (for a UI, metrics, logs...)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext
    from dockwriter.results import PackageResult, RunResult, StepResult
    from dockwriter.steps.base import Step
    from dockwriter.steps.plan import Plan
    from dockwriter.workspace.package import Package


class Reporter:
    """Receives progress events. Every method does nothing by default, so
    subclasses override only what they need."""

    def run_started(self, packages: list[Package]) -> None:
        """The packages that will build, in order."""

    def package_started(self, ctx: BuildContext, plan: Plan) -> None:
        """A package was planned and is about to run."""

    def step_started(self, ctx: BuildContext, step: Step) -> None:
        """A step (with its hooks) is about to run."""

    def step_finished(self, ctx: BuildContext, step: Step, result: StepResult) -> None:
        """A step ended; ``result.status`` says whether it failed."""

    def package_finished(self, result: PackageResult) -> None:
        """A package ended: ok, failed, or skipped (a dependency failed)."""

    def run_finished(self, result: RunResult) -> None:
        """The run ended, successfully or not."""


class MultiReporter(Reporter):
    """Sends every event to several reporters."""

    def __init__(self, *reporters: Reporter) -> None:
        self.reporters = list(reporters)

    def run_started(self, packages: list[Package]) -> None:
        for r in self.reporters:
            r.run_started(packages)

    def package_started(self, ctx: BuildContext, plan: Plan) -> None:
        for r in self.reporters:
            r.package_started(ctx, plan)

    def step_started(self, ctx: BuildContext, step: Step) -> None:
        for r in self.reporters:
            r.step_started(ctx, step)

    def step_finished(self, ctx: BuildContext, step: Step, result: StepResult) -> None:
        for r in self.reporters:
            r.step_finished(ctx, step, result)

    def package_finished(self, result: PackageResult) -> None:
        for r in self.reporters:
            r.package_finished(result)

    def run_finished(self, result: RunResult) -> None:
        for r in self.reporters:
            r.run_finished(result)
