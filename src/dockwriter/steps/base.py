from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from dockwriter.core.artifacts import Artifact
from dockwriter.core.phases import Phase

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext
    from dockwriter.providers.base import Provider


class Step(ABC):
    """One unit of work in a phase, contributed by a provider.

    Class attributes describe the step to the planner:

    - ``name``: unique, dotted (``"docker.build"``). Used by ``skip`` and hooks.
    - ``phase``: the phase it belongs to.
    - ``requires``: artifact types that must be produced earlier in the run.
      If none of the planned steps produces them, planning fails with a hint.
    - ``produces``: artifact types it creates.
    - ``after``: step names that must run before it when both are planned.
    - ``order``: tie-breaker within a phase (lower first).
    - ``override``: replace the step that has the same ``name`` (for example
      a plugin's own ``docker.build``). Skip patterns and hooks that name the
      step keep working. Without ``override`` a duplicate name is an error.

    These are normally set on the class; a step built from config (such as a
    shell step) sets them on the instance.
    """

    name: str
    phase: Phase
    description: str = ""
    requires: tuple[type[Artifact], ...] = ()
    produces: tuple[type[Artifact], ...] = ()
    after: tuple[str, ...] = ()
    order: int = 100
    override: bool = False

    def __init__(self, provider: Provider) -> None:
        self.provider = provider

    def enabled(self, ctx: BuildContext) -> bool:
        """Whether config turns this step on for the package. Default: always."""
        return True

    def check(self, ctx: BuildContext) -> None:  # noqa: B027
        """Validate config at plan time, before anything runs. Raise ConfigError."""

    @abstractmethod
    def run(self, ctx: BuildContext) -> None:
        """Do the work. Respect ``ctx.dry_run``."""

    def __repr__(self) -> str:
        return f"<Step {self.name} ({self.phase.value})>"
