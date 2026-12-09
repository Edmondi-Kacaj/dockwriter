"""Hooks: run your own code before, after, around, on error of, or always after
a phase or a step.

Write hooks with the decorators::

    from dockwriter.hooks import before, after, around, on_error, always

    @before("build")                     # before the build phase
    def check(event): ...

    @after(step="registry.push")         # after one step
    def notify(event): ...

    @around(step="*")                    # around every step ("during")
    def timer(event):
        started = time.monotonic()
        yield                            # the step runs here
        print(event.step.name, time.monotonic() - started)

    @on_error("publish")                 # when the publish phase fails
    def alert(event): print(event.error)

    @always("publish")                   # after publish, success or failure
    def cleanup(event): ...

Put them in ``dockwriter_hooks.py`` or in a ``dockwriter_hooks/`` folder next
to the package (or at the workspace root, to apply to every package).
"""

from dockwriter.hooks.decorators import after, always, around, before, on_error
from dockwriter.hooks.hook import Hook, HookEvent, HookKind
from dockwriter.hooks.manager import HookManager

__all__ = [
    "Hook",
    "HookEvent",
    "HookKind",
    "HookManager",
    "after",
    "always",
    "around",
    "before",
    "on_error",
]
