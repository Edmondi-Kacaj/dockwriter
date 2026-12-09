from __future__ import annotations

import inspect
from collections.abc import Callable, Generator
from typing import Any, TypeVar

from dockwriter.core.errors import ConfigError
from dockwriter.hooks.hook import Hook, HookEvent, HookKind

T = TypeVar("T")


class HookManager:
    """Stores hooks and runs a target (phase or step) wrapped by the matching ones.

    Order of execution for one target::

        BEFORE hooks
        AROUND hooks enter (outermost first)
            the target
        AROUND hooks exit (innermost first)
        AFTER hooks             (only on success)
        ON_ERROR hooks          (only on failure, then the error is re-raised)
        ALWAYS hooks            (in both cases)
    """

    def __init__(self, hooks: list[Hook] | None = None) -> None:
        self._hooks: list[Hook] = list(hooks or [])

    def add(self, hook: Hook) -> None:
        if hook.kind is HookKind.AROUND and not inspect.isgeneratorfunction(hook.func):
            raise ConfigError(f"Around hook '{hook.name}' must be a generator function (use yield)")
        self._hooks.append(hook)

    def copy(self) -> HookManager:
        return HookManager(self._hooks)

    def all(self) -> list[Hook]:
        return list(self._hooks)

    def __len__(self) -> int:
        return len(self._hooks)

    def matching(self, kind: HookKind, event: HookEvent) -> list[Hook]:
        step_name = event.step.name if event.step else None
        found = [h for h in self._hooks if h.kind is kind and h.matches(event.phase, step_name)]
        return sorted(found, key=lambda h: h.order)

    def _call_all(self, kind: HookKind, event: HookEvent) -> None:
        for hook in self.matching(kind, event):
            hook.func(event)

    def run(self, event: HookEvent, target: Callable[[], T]) -> T:
        """Run ``target()`` wrapped by every hook that matches ``event``."""
        self._call_all(HookKind.BEFORE, event)

        entered: list[Generator[Any, None, None]] = []
        try:
            for hook in self.matching(HookKind.AROUND, event):
                gen = hook.func(event)
                next(gen)
                entered.append(gen)

            result = target()

            for gen in reversed(entered):
                try:
                    next(gen)
                except StopIteration:
                    pass
                else:
                    raise ConfigError("Around hooks must yield exactly once")
            entered.clear()
        except BaseException as exc:
            for gen in reversed(entered):
                try:
                    gen.throw(exc)
                except StopIteration:
                    pass
                except BaseException as hook_exc:
                    if hook_exc is not exc:
                        raise
            event.error = exc
            self._call_all(HookKind.ON_ERROR, event)
            raise
        else:
            self._call_all(HookKind.AFTER, event)
            return result
        finally:
            self._call_all(HookKind.ALWAYS, event)
