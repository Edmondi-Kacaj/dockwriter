from __future__ import annotations

import fnmatch
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from dockwriter.core.artifacts import Artifact
from dockwriter.core.errors import ConfigError, PlanError
from dockwriter.core.phases import Phase
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class StepStatus(StrEnum):
    RUN = "run"
    SKIPPED = "skipped"
    """Turned off with ``skip``."""
    DISABLED = "disabled"
    """Not enabled by config."""


@dataclass
class PlannedStep:
    step: Step
    status: StepStatus
    reason: str = ""


@dataclass
class Plan:
    """The ordered steps that will run for one package."""

    package: str
    phases: dict[Phase, list[PlannedStep]] = field(default_factory=dict)

    def steps_to_run(self, phase: Phase) -> list[Step]:
        return [p.step for p in self.phases.get(phase, []) if p.status is StepStatus.RUN]

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly form, for ``dockwriter plan --json``."""
        return {
            "package": self.package,
            "phases": {
                phase.value: [
                    {
                        "name": p.step.name,
                        "status": p.status.value,
                        "reason": p.reason or None,
                        "provider": p.step.provider.name,
                        "override": p.step.override,
                        "description": p.step.description or None,
                    }
                    for p in planned
                ]
                for phase, planned in self.phases.items()
            },
        }

    def describe(self, *, verbose: bool = False) -> str:
        """Human-readable plan, e.g. for ``dockwriter plan``."""
        lines = [f"{self.package}"]
        for phase, planned in self.phases.items():
            lines.append(f"  {phase.value}")
            shown = [p for p in planned if verbose or p.status is not StepStatus.DISABLED]
            if not shown:
                lines.append("    (nothing to do)")
            for p in shown:
                mark = {"run": "+", "skipped": "-", "disabled": "."}[p.status.value]
                notes = []
                if p.status is not StepStatus.RUN:
                    notes.append(f"{p.status.value}{': ' + p.reason if p.reason else ''}")
                if p.step.override:
                    notes.append(f"overridden by {p.step.provider.name}")
                note = f"  ({'; '.join(notes)})" if notes else ""
                lines.append(f"    {mark} {p.step.name}{note}")
        return "\n".join(lines)


def _matches_any(name: str, patterns: Iterable[str]) -> bool:
    return any(fnmatch.fnmatchcase(name, pat) for pat in patterns)


class Planner:
    """Turns phases + steps into a checked, ordered plan for one package."""

    def __init__(self, steps: list[Step]) -> None:
        self.steps = self.apply_overrides(steps)

    @staticmethod
    def apply_overrides(steps: list[Step]) -> list[Step]:
        """Resolve steps that share a name.

        A step with ``override = True`` replaces the step of the same name, in
        that step's place. If several override the same step, the last one
        registered wins (package plugins load after workspace plugins, which
        load after installed ones).

        Raises:
            ConfigError: For two steps with one name and no override, or an
                override of a step that doesn't exist.
        """
        groups: dict[str, list[Step]] = {}
        for step in steps:
            groups.setdefault(step.name, []).append(step)
        resolved: list[Step] = []
        for name, group in groups.items():
            originals = [s for s in group if not s.override]
            overrides = [s for s in group if s.override]
            if len(originals) > 1:
                owners = ", ".join(s.provider.name for s in originals)
                raise ConfigError(
                    f"Two steps are named '{name}' (from {owners}). Rename one, or set "
                    "override = true on the one that should replace the other."
                )
            if overrides and not originals:
                raise ConfigError(
                    f"Step '{name}' has override = true, but there is no step named "
                    f"'{name}' to override"
                )
            resolved.append(overrides[-1] if overrides else originals[0])
        return resolved

    def plan(self, ctx: BuildContext, phases: list[Phase], *, skip: Iterable[str] = ()) -> Plan:
        """Build the plan.

        Raises:
            ConfigError: If an enabled step's config check fails (any phase).
            PlanError: If a step needs an artifact no earlier planned step produces.
        """
        skip = [*skip, *ctx.package.core.skip]
        plan = Plan(package=ctx.name)

        # Check the config of every enabled step, not only those in the requested
        # phases, so `validate` catches mistakes in publish config too.
        for step in self.steps:
            if step.enabled(ctx) and not _matches_any(step.name, skip):
                step.check(ctx)
        available: set[type[Artifact]] = set()

        for phase in phases:
            planned: list[PlannedStep] = []
            for step in self._ordered(s for s in self.steps if s.phase is phase):
                if not step.enabled(ctx):
                    planned.append(PlannedStep(step, StepStatus.DISABLED, "not enabled in config"))
                elif _matches_any(step.name, skip):
                    planned.append(PlannedStep(step, StepStatus.SKIPPED, "skip"))
                else:
                    missing = [a for a in step.requires if a not in available]
                    if missing:
                        raise PlanError(self._missing_hint(ctx, step, missing))
                    available.update(step.produces)
                    planned.append(PlannedStep(step, StepStatus.RUN))
            plan.phases[phase] = planned
        return plan

    def _missing_hint(self, ctx: BuildContext, step: Step, missing: list[type[Artifact]]) -> str:
        parts = []
        for kind in missing:
            producers = [s for s in self.steps if kind in s.produces]
            if producers:
                who = ", ".join(f"'{p.name}' ({p.phase.value} phase)" for p in producers)
                parts.append(f"{kind.kind}, produced by {who}")
            else:
                parts.append(f"{kind.kind}, which no installed step produces")
        return (
            f"[{ctx.name}] Step '{step.name}' needs {'; '.join(parts)}. "
            "Run the earlier phase too (don't use --only), enable that step in config, "
            "or remove it from skip."
        )

    def _ordered(self, steps: Iterable[Step]) -> list[Step]:
        """Topologically order steps of one phase: producers before consumers, ``after``
        names respected, ties broken by (order, name)."""
        pending = sorted(steps, key=lambda s: (s.order, s.name))
        names = {s.name for s in pending}
        deps: dict[str, set[str]] = {}
        for s in pending:
            d = {a for a in s.after if a in names}
            d |= {p.name for p in pending if p is not s and set(p.produces) & set(s.requires)}
            deps[s.name] = d

        ordered: list[Step] = []
        done: set[str] = set()
        while pending:
            ready = next((s for s in pending if deps[s.name] <= done), None)
            if ready is None:
                cycle = ", ".join(s.name for s in pending)
                raise PlanError(f"Steps depend on each other in a cycle: {cycle}")
            ordered.append(ready)
            done.add(ready.name)
            pending.remove(ready)
        return ordered
