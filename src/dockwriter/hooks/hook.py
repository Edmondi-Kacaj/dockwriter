from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from dockwriter.core.phases import Phase

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext
    from dockwriter.steps.base import Step


class HookKind(StrEnum):
    """When a hook runs relative to its target (a phase or a step)."""

    BEFORE = "before"
    """Before the target starts. Raising stops the build."""
    AROUND = "around"
    """Wraps the target ("during"): a generator that yields once while it runs."""
    AFTER = "after"
    """After the target succeeded."""
    ON_ERROR = "on_error"
    """When the target failed. ``event.error`` holds the exception; it is re-raised after."""
    ALWAYS = "always"
    """After the target, whether it succeeded or failed."""


@dataclass
class HookEvent:
    """What a hook receives."""

    ctx: BuildContext
    phase: Phase
    step: Step | None = None
    """The step for step hooks; None for phase hooks."""
    error: BaseException | None = None

    @property
    def target(self) -> str:
        """``"phase:<name>"`` or ``"step:<name>"``, handy for logging."""
        return f"step:{self.step.name}" if self.step else f"phase:{self.phase.value}"


ANY_STEP = "*"


@dataclass(frozen=True)
class Hook:
    """One hook registration.

    Matching:

    - ``step=None``: a phase hook. Runs around ``phase``, or every phase when
      ``phase`` is None too.
    - ``step="<name>"``: runs around that step. ``step="*"`` matches every
      step; combine with ``phase`` to limit it to one phase's steps.
    """

    kind: HookKind
    func: Callable[..., Any]
    phase: Phase | None = None
    step: str | None = None
    order: int = 100
    """Lower runs first (for AROUND: lower wraps outermost)."""

    @property
    def name(self) -> str:
        return getattr(self.func, "__qualname__", repr(self.func))

    def matches(self, phase: Phase, step: str | None) -> bool:
        """Whether this hook applies to ``phase`` (and ``step`` for step-level events)."""
        if self.phase is not None and self.phase != phase:
            return False
        if step is None:
            return self.step is None
        return self.step is not None and self.step in (ANY_STEP, step)
