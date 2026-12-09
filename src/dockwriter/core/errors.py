from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from dockwriter.results import RunResult


class DockwriterError(Exception):
    """Base exception for dockwriter.

    ``result`` is set when the error ends a run, so callers can see what had
    finished. ``exit_code`` is what the CLI exits with.
    """

    exit_code: ClassVar[int] = 1
    result: RunResult | None = None


class ConfigError(DockwriterError):
    """Invalid or missing configuration."""

    exit_code = 2


class PlanError(DockwriterError):
    """The requested steps can't run together (for example a missing prerequisite)."""

    exit_code = 2


class LifecycleError(DockwriterError):
    """A step failed while running."""


class BuildFailed(DockwriterError):
    """One or more packages failed in a ``keep_going`` run. See ``result``."""

    def __init__(self, result: RunResult) -> None:
        failed = [p.name for p in result.failed]
        super().__init__(f"{len(failed)} package(s) failed: {', '.join(failed)}")
        self.result = result
