from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from dockwriter.core.phases import Phase
from dockwriter.hooks.hook import Hook, HookKind

F = TypeVar("F", bound=Callable[..., Any])

HOOKS_ATTR = "__dockwriter_hooks__"
"""Attribute where decorators record the hooks declared on a function."""


def _decorator(
    kind: HookKind, phase: str | Phase | None, step: str | None, order: int
) -> Callable[[F], F]:
    parsed = Phase.parse(phase) if phase is not None else None

    def wrap(func: F) -> F:
        hooks: list[Hook] = list(getattr(func, HOOKS_ATTR, []))
        hooks.append(Hook(kind=kind, func=func, phase=parsed, step=step, order=order))
        setattr(func, HOOKS_ATTR, hooks)
        return func

    return wrap


def before(
    phase: str | Phase | None = None, *, step: str | None = None, order: int = 100
) -> Callable[[F], F]:
    """Run ``func(event)`` before a phase (or a step with ``step=``)."""
    return _decorator(HookKind.BEFORE, phase, step, order)


def after(
    phase: str | Phase | None = None, *, step: str | None = None, order: int = 100
) -> Callable[[F], F]:
    """Run ``func(event)`` after a phase or step succeeded."""
    return _decorator(HookKind.AFTER, phase, step, order)


def around(
    phase: str | Phase | None = None, *, step: str | None = None, order: int = 100
) -> Callable[[F], F]:
    """Wrap a phase or step. ``func(event)`` must be a generator that yields once."""
    return _decorator(HookKind.AROUND, phase, step, order)


def on_error(
    phase: str | Phase | None = None, *, step: str | None = None, order: int = 100
) -> Callable[[F], F]:
    """Run ``func(event)`` when a phase or step fails (``event.error`` is set)."""
    return _decorator(HookKind.ON_ERROR, phase, step, order)


def always(
    phase: str | Phase | None = None, *, step: str | None = None, order: int = 100
) -> Callable[[F], F]:
    """Run ``func(event)`` after a phase or step, whether it succeeded or failed."""
    return _decorator(HookKind.ALWAYS, phase, step, order)
