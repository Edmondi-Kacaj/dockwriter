from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from dockwriter import Engine, RunOptions
from dockwriter.core.errors import ConfigError, LifecycleError
from dockwriter.core.phases import Phase
from dockwriter.hooks import Hook, HookEvent, HookKind, HookManager, after, around, before

from .helpers import APP, run

Write = Callable[[str, str], Path]


def _event(phase: Phase = Phase.BUILD) -> HookEvent:
    return HookEvent(ctx=None, phase=phase)  # type: ignore[arg-type]


def test_hook_order_on_success() -> None:
    calls: list[str] = []
    mgr = HookManager()

    def around_hook(event: HookEvent) -> Iterator[None]:
        calls.append("around-enter")
        yield
        calls.append("around-exit")

    mgr.add(Hook(HookKind.BEFORE, lambda e: calls.append("before"), Phase.BUILD))
    mgr.add(Hook(HookKind.AROUND, around_hook, Phase.BUILD))
    mgr.add(Hook(HookKind.AFTER, lambda e: calls.append("after"), Phase.BUILD))
    mgr.add(Hook(HookKind.ON_ERROR, lambda e: calls.append("on_error"), Phase.BUILD))
    mgr.add(Hook(HookKind.ALWAYS, lambda e: calls.append("always"), Phase.BUILD))
    mgr.add(Hook(HookKind.BEFORE, lambda e: calls.append("other-phase"), Phase.PUBLISH))

    assert mgr.run(_event(), lambda: calls.append("target") or 42) == 42
    assert calls == ["before", "around-enter", "target", "around-exit", "after", "always"]


def test_hook_order_on_failure() -> None:
    calls: list[str] = []
    mgr = HookManager()

    def around_hook(event: HookEvent) -> Iterator[None]:
        calls.append("around-enter")
        try:
            yield
        finally:
            calls.append("around-exit")

    def failing() -> None:
        raise RuntimeError("boom")

    mgr.add(Hook(HookKind.AROUND, around_hook))
    mgr.add(Hook(HookKind.AFTER, lambda e: calls.append("after")))
    mgr.add(Hook(HookKind.ON_ERROR, lambda e: calls.append(f"on_error:{e.error}")))
    mgr.add(Hook(HookKind.ALWAYS, lambda e: calls.append("always")))

    with pytest.raises(RuntimeError, match="boom"):
        mgr.run(_event(), failing)
    assert calls == ["around-enter", "around-exit", "on_error:boom", "always"]


def test_around_hook_must_be_generator() -> None:
    with pytest.raises(ConfigError, match="generator"):
        HookManager().add(Hook(HookKind.AROUND, lambda e: None))


def test_step_hooks_match_by_name_and_wildcard() -> None:
    hook = Hook(HookKind.BEFORE, print, step="docker.build")
    assert hook.matches(Phase.BUILD, "docker.build")
    assert not hook.matches(Phase.BUILD, "python.build")
    assert not hook.matches(Phase.BUILD, None)  # not a phase hook
    wildcard = Hook(HookKind.BEFORE, print, phase=Phase.BUILD, step="*")
    assert wildcard.matches(Phase.BUILD, "anything")
    assert not wildcard.matches(Phase.PUBLISH, "anything")


def test_decorators_record_hooks() -> None:
    @before("build")
    @after(step="registry.push")
    def hook(event: HookEvent) -> None: ...

    recorded = hook.__dockwriter_hooks__  # type: ignore[attr-defined]
    assert {(h.kind, h.phase, h.step) for h in recorded} == {
        (HookKind.BEFORE, Phase.BUILD, None),
        (HookKind.AFTER, None, "registry.push"),
    }

    @around("publish")
    def gen(event: HookEvent) -> Iterator[None]:
        yield

    assert gen.__dockwriter_hooks__[0].kind is HookKind.AROUND  # type: ignore[attr-defined]


HOOK_FILE = """
from pathlib import Path
from dockwriter.hooks import before, around, on_error

LOG = Path({log!r})

def _log(text):
    with LOG.open("a") as fh:
        fh.write(text + "\\n")

@before("validate")
def first(event):
    _log("{tag}:before:" + event.ctx.name)

@around(step="core.check-config")
def wrap(event):
    _log("{tag}:enter:" + event.step.name)
    yield
    _log("{tag}:exit:" + event.step.name)
"""


def test_hook_files_and_folders_are_scoped(tmp_path: Path, write: Write) -> None:
    log = tmp_path / "log.txt"
    write(
        "pyproject.toml",
        '[project]\nname = "root"\nversion = "1"\n[tool.dockwriter]\n'
        '[tool.uv.workspace]\nmembers = ["svc/*"]\n',
    )
    write("dockwriter_hooks.py", HOOK_FILE.format(log=str(log), tag="root"))
    for name in ("api", "worker"):
        write(
            f"svc/{name}/pyproject.toml",
            f'[project]\nname = "{name}"\nversion = "1"\n[tool.dockwriter]\n',
        )
    write("svc/api/dockwriter_hooks/timing.py", HOOK_FILE.format(log=str(log), tag="api"))

    run(tmp_path, "validate", all_packages=True)
    lines = log.read_text().splitlines()

    assert lines.count("root:before:root") == 1
    assert lines.count("root:before:api") == 1
    assert lines.count("root:before:worker") == 1
    assert lines.count("api:before:api") == 1
    assert not any(line.startswith("api:") and "worker" in line for line in lines)
    assert "api:enter:core.check-config" in lines


def test_failing_step_triggers_on_error_hook(tmp_path: Path, write: Write) -> None:
    errors: list[str] = []
    write(
        "pyproject.toml",
        APP + 'required_props = ["needed"]\n',
    )
    engine = Engine()

    @before("validate")
    def noop(event: HookEvent) -> None: ...

    engine.registry.add_hook(
        Hook(HookKind.ON_ERROR, lambda e: errors.append(e.target), step="core.check-config")
    )
    with pytest.raises(ConfigError, match="needed"):
        engine.run(tmp_path, RunOptions(phases=["validate"]))
    assert errors == ["step:core.check-config"]


def test_hook_exception_stops_build(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP)
    engine = Engine()

    def stop(event: HookEvent) -> None:
        raise LifecycleError("stopped by hook")

    engine.registry.add_hook(Hook(HookKind.BEFORE, stop, Phase.RENDER))
    with pytest.raises(LifecycleError, match="stopped by hook"):
        engine.run(tmp_path, RunOptions(phases=["build"]))
