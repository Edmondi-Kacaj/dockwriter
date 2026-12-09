"""What a run did: per step, per package and for the whole run.

Every object has ``to_dict()`` for JSON output (``dockwriter run --json``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from dockwriter.core.phases import Phase

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext
    from dockwriter.steps.plan import Plan


class Status(StrEnum):
    PENDING = "pending"
    """Not run (yet): the run stopped before it."""
    OK = "ok"
    FAILED = "failed"
    SKIPPED = "skipped"
    """Not run on purpose, e.g. a package whose dependency failed."""


@dataclass
class StepResult:
    name: str
    phase: Phase
    status: Status = Status.PENDING
    duration: float = 0.0
    """Seconds, including the step's hooks."""
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "phase": self.phase.value,
            "status": self.status.value,
            "duration": round(self.duration, 3),
            "error": self.error,
        }


@dataclass
class PackageResult:
    """One package's outcome. ``context`` and ``plan`` are set once it was planned."""

    name: str
    version: str
    status: Status = Status.PENDING
    duration: float = 0.0
    steps: list[StepResult] = field(default_factory=list)
    error: str | None = None
    reason: str = ""
    """Why it was skipped."""
    context: BuildContext | None = None
    plan: Plan | None = None

    @property
    def ok(self) -> bool:
        return self.status is Status.OK

    def to_dict(self) -> dict[str, Any]:
        artifacts = self.context.artifacts.all() if self.context else []
        return {
            "name": self.name,
            "version": self.version,
            "status": self.status.value,
            "duration": round(self.duration, 3),
            "error": self.error,
            "reason": self.reason or None,
            "target": str(self.context.paths.target) if self.context else None,
            "steps": [s.to_dict() for s in self.steps],
            "artifacts": [a.to_dict() for a in artifacts],
        }


@dataclass
class RunResult:
    packages: dict[str, PackageResult] = field(default_factory=dict)
    duration: float = 0.0
    dry_run: bool = False

    @property
    def ok(self) -> bool:
        return all(p.ok for p in self.packages.values())

    @property
    def failed(self) -> list[PackageResult]:
        return [p for p in self.packages.values() if p.status is Status.FAILED]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "dry_run": self.dry_run,
            "duration": round(self.duration, 3),
            "packages": [p.to_dict() for p in self.packages.values()],
        }
