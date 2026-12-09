from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum

from dockwriter.core.errors import ConfigError


class Phase(StrEnum):
    """Lifecycle phases, in the order they run."""

    VALIDATE = "validate"
    RENDER = "render"
    BUILD = "build"
    PACKAGE = "package"
    PUBLISH = "publish"

    @property
    def position(self) -> int:
        """Position of the phase in the lifecycle (validate is 0)."""
        return list(Phase).index(self)

    @classmethod
    def parse(cls, value: str | Phase) -> Phase:
        """Turn a name such as ``"Build"`` into a ``Phase``.

        Raises:
            ConfigError: If the name is not a phase.
        """
        if isinstance(value, Phase):
            return value
        try:
            return cls(str(value).strip().lower())
        except ValueError as exc:
            valid = ", ".join(p.value for p in cls)
            raise ConfigError(f"Unknown phase '{value}'. Valid: {valid}") from exc

    @classmethod
    def up_to(cls, phase: Phase) -> list[Phase]:
        """Every phase from the start up to and including ``phase`` (Maven's rule)."""
        return list(cls)[: phase.position + 1]

    @classmethod
    def select(cls, requested: Iterable[str | Phase] | None, *, only: bool = False) -> list[Phase]:
        """Phases to run for a request.

        Asking for a phase runs every phase before it too. With ``only=True``,
        exactly the requested phases run, in lifecycle order. Nothing requested
        means the whole lifecycle.
        """
        wanted = {cls.parse(p) for p in requested or []}
        if not wanted:
            return list(cls)
        if only:
            return [p for p in cls if p in wanted]
        return cls.up_to(max(wanted, key=lambda p: p.position))
