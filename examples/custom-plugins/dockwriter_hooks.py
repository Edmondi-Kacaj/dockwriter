"""Package hooks: loaded automatically because of the file name."""

from pathlib import Path

from dockwriter import LifecycleError
from dockwriter.hooks import around, before


@before("validate")
def changelog_has_this_version(event):
    """Stop early when CHANGELOG.md doesn't mention the version being built."""
    ctx = event.ctx
    changelog = Path(ctx.package.root, "CHANGELOG.md")
    if f"## {ctx.version}" not in changelog.read_text():
        raise LifecycleError(f"[{ctx.name}] Add a '## {ctx.version}' section to CHANGELOG.md")


@around(step="*")
def slow_steps(event):
    """Around every step ("during"): warn about steps slower than 5 seconds."""
    import time

    started = time.monotonic()
    yield
    took = time.monotonic() - started
    if took > 5:
        event.ctx.log.warning("[%s] %s took %.1fs", event.ctx.name, event.step.name, took)
