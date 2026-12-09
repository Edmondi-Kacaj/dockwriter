from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

import dockwriter
from dockwriter import LifecycleError, Reporter, Status

from .helpers import APP

Write = Callable[[str, str], Path]
PY = sys.executable.replace("\\", "/")

STEPS = f"""
[[tool.dockwriter.steps]]
name = "one"
phase = "render"
run = ["{PY}", "-c", "pass"]

[[tool.dockwriter.steps]]
name = "two"
phase = "build"
run = ["{PY}", "-c", "raise SystemExit(1)"]
"""


def test_run_returns_results_with_timings(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + STEPS)
    result = dockwriter.run("render", path=tmp_path)
    assert result.ok
    pkg = result.packages["app"]
    assert pkg.status is Status.OK
    assert [s.name for s in pkg.steps] == ["core.check-config", "one"]
    assert all(s.status is Status.OK and s.duration >= 0 for s in pkg.steps)
    json.dumps(result.to_dict())


def test_failure_carries_partial_result(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + STEPS)
    with pytest.raises(LifecycleError) as info:
        dockwriter.run("build", path=tmp_path)
    result = info.value.result
    assert result is not None and not result.ok
    steps = {s.name: s.status for s in result.packages["app"].steps}
    assert steps == {"core.check-config": Status.OK, "one": Status.OK, "two": Status.FAILED}


def test_reporter_receives_events(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + STEPS)
    events: list[str] = []

    class Recorder(Reporter):
        def run_started(self, packages):  # type: ignore[no-untyped-def]
            events.append(f"run:{[p.name for p in packages]}")

        def step_started(self, ctx, step):  # type: ignore[no-untyped-def]
            events.append(f"start:{step.name}")

        def step_finished(self, ctx, step, result):  # type: ignore[no-untyped-def]
            events.append(f"end:{step.name}:{result.status}")

        def package_finished(self, result):  # type: ignore[no-untyped-def]
            events.append(f"package:{result.status}")

        def run_finished(self, result):  # type: ignore[no-untyped-def]
            events.append(f"done:{result.ok}")

    with pytest.raises(LifecycleError):
        dockwriter.run("build", path=tmp_path, reporter=Recorder())
    assert events == [
        "run:['app']",
        "start:core.check-config",
        "end:core.check-config:ok",
        "start:one",
        "end:one:ok",
        "start:two",
        "end:two:failed",
        "package:failed",
        "done:False",
    ]


def test_plan_workspace_and_properties(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + STEPS + '[tool.dockwriter.properties]\nregion = "eu"\n')
    (plan,) = dockwriter.plan("build", path=tmp_path, skip=["two"])
    assert "- two  (skipped: skip)" in plan.describe()
    assert list(dockwriter.load_workspace(tmp_path).packages) == ["app"]
    props = dockwriter.properties(path=tmp_path, properties={"x": "1"})
    assert (props["region"].value, props["region"].source) == ("eu", "config")
    assert props["x"].source == "cli"
