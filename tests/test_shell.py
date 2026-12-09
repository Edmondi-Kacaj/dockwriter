from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from dockwriter import Engine, RunOptions
from dockwriter.core.errors import ConfigError, LifecycleError, PlanError
from dockwriter.workspace import Workspace

from .helpers import APP, DOCKER_APP, run

Write = Callable[[str, str], Path]
PY = sys.executable.replace("\\", "/")


def _steps(write: Write, steps: str, base: str = APP) -> None:
    write("pyproject.toml", base + steps)


def _plan(tmp_path: Path, *phases: str, **options: object) -> str:
    plans = Engine().plan(tmp_path, RunOptions(phases=list(phases), **options))  # type: ignore[arg-type]
    return "\n".join(p.describe() for p in plans)


def test_shell_step_runs_with_properties_and_env(tmp_path: Path, write: Write) -> None:
    write(
        "write_info.py",
        "import os, sys\n"
        "out = os.path.join(os.environ['DOCKWRITER_TARGET'], 'info.txt')\n"
        "open(out, 'w').write(' '.join(sys.argv[1:]) + ' ' + os.environ['GREETING'])\n",
    )
    _steps(
        write,
        f"""
[[tool.dockwriter.steps]]
name = "info"
phase = "render"
run = ["{PY}", "write_info.py", "${{project.name}}", "${{project.version}}"]
env = {{ GREETING = "hi ${{project.name}}" }}
""",
    )
    run(tmp_path, "render")
    assert (tmp_path / "target/info.txt").read_text() == "app 1.2.0 hi app"


def test_string_command_and_shell_mode(tmp_path: Path, write: Write) -> None:
    _steps(
        write,
        f"""
[[tool.dockwriter.steps]]
name = "split"
phase = "build"
run = "{PY} -c 'open(\\"target/a.txt\\", \\"w\\").write(\\"a b\\")'"

[[tool.dockwriter.steps]]
name = "piped"
phase = "build"
shell = true
after = ["split"]
order = 1
run = "cat target/a.txt > target/b.txt && echo ok >> target/b.txt"
""",
    )
    run(tmp_path, "build")
    assert (tmp_path / "target/a.txt").read_text() == "a b"
    assert (tmp_path / "target/b.txt").read_text() == "a bok\n"


def test_failing_command_stops_the_build(tmp_path: Path, write: Write) -> None:
    _steps(
        write,
        f"""
[[tool.dockwriter.steps]]
name = "tests"
phase = "validate"
run = ["{PY}", "-c", "raise SystemExit(3)"]
""",
    )
    with pytest.raises(LifecycleError, match=r"'tests' failed.*code 3"):
        run(tmp_path, "validate")


def test_missing_program(tmp_path: Path, write: Write) -> None:
    _steps(
        write, '[[tool.dockwriter.steps]]\nname = "x"\nphase = "build"\nrun = "no-such-cmd-xyz"\n'
    )
    with pytest.raises(LifecycleError, match="command not found"):
        run(tmp_path, "build")


def test_dry_run_runs_nothing(tmp_path: Path, write: Write) -> None:
    _steps(write, '[[tool.dockwriter.steps]]\nname = "x"\nphase = "build"\nrun = "false"\n')
    run(tmp_path, "build", dry_run=True)


def test_shell_steps_show_in_plan_and_can_be_disabled(tmp_path: Path, write: Write) -> None:
    _steps(
        write,
        """
[[tool.dockwriter.steps]]
name = "lint"
phase = "validate"
run = "ruff check"

[[tool.dockwriter.steps]]
name = "old"
phase = "validate"
run = "true"
enabled = false
""",
    )
    out = _plan(tmp_path, "validate")
    assert "+ lint" in out
    assert "old" not in out
    verbose = Engine().plan(tmp_path, RunOptions(phases=["validate"]))[0].describe(verbose=True)
    assert ". old  (disabled: not enabled in config)" in verbose


def test_shell_override_of_docker_build(tmp_path: Path, write: Write) -> None:
    _steps(
        write,
        """
[[tool.dockwriter.steps]]
name = "docker.build"
override = true
phase = "build"
run = "docker buildx bake"
""",
        base=DOCKER_APP,
    )
    write("Dockerfile", "FROM scratch\n")
    assert "+ docker.build  (overridden by shell)" in _plan(tmp_path, "build")
    # A shell step produces no image object, so pushing it can't be planned.
    write(
        "pyproject.toml",
        (tmp_path / "pyproject.toml")
        .read_text()
        .replace("[tool.dockwriter.registry]\n", "[tool.dockwriter.registry]\nenabled = true\n"),
    )
    with pytest.raises(PlanError, match=r"registry\.push"):
        _plan(tmp_path, "publish")


@pytest.mark.parametrize(
    ("step", "message"),
    [
        ('name = "x"\nphase = "deploy"\nrun = "true"', "phase"),
        ('name = "x"\nphase = "build"', "run"),
        ('name = "has space"\nphase = "build"\nrun = "true"', "name"),
        ('name = "x"\nphase = "build"\nrun = "true"\ntypo = 1', "typo"),
        ('name = "x"\nphase = "build"\nrun = "true"\ncwd = "../.."', "cwd"),
    ],
)
def test_invalid_shell_steps(tmp_path: Path, write: Write, step: str, message: str) -> None:
    _steps(write, f"[[tool.dockwriter.steps]]\n{step}\n")
    with pytest.raises(ConfigError, match=message):
        run(tmp_path, "validate")


# Workspace-wide settings


def _workspace(write: Write, workspace: str) -> None:
    write(
        "pyproject.toml",
        '[project]\nname = "root"\nversion = "1"\n[tool.uv.workspace]\nmembers = ["svc/*"]\n'
        "[tool.dockwriter.workspace]\n" + workspace,
    )
    for name in ("api", "worker"):
        write(
            f"svc/{name}/pyproject.toml",
            f'[project]\nname = "{name}"\nversion = "1"\n'
            '[[tool.dockwriter.steps]]\nname = "tests"\nphase = "validate"\nrun = "false"\n'
            '[[tool.dockwriter.steps]]\nname = "lint"\nphase = "validate"\nrun = "true"\n',
        )


def test_workspace_skip_applies_to_every_package(tmp_path: Path, write: Write) -> None:
    _workspace(write, 'skip = ["tests"]\n')
    ws = Workspace.load(tmp_path)
    assert sorted(ws.packages) == ["api", "worker"]
    out = _plan(tmp_path, "validate", all_packages=True)
    assert out.count("- tests  (skipped: skip)") == 2
    run(tmp_path, "validate", all_packages=True)  # 'false' never runs


def test_skip_from_environment(
    tmp_path: Path, write: Write, monkeypatch: pytest.MonkeyPatch
) -> None:
    _workspace(write, "")
    monkeypatch.setenv("DOCKWRITER_SKIP", "tests, lint")
    out = _plan(tmp_path, "validate", all_packages=True)
    assert out.count("(skipped: skip)") == 4


def test_workspace_properties_are_defaults(tmp_path: Path, write: Write) -> None:
    write(
        "pyproject.toml",
        '[project]\nname = "root"\nversion = "1"\n[tool.uv.workspace]\nmembers = ["svc/*"]\n'
        '[tool.dockwriter.workspace.properties]\nregion = "eu"\nteam = "core"\n',
    )
    write(
        "svc/api/pyproject.toml",
        '[project]\nname = "api"\nversion = "1"\n[tool.dockwriter.properties]\nteam = "api"\n',
    )
    ctx = run(tmp_path, "validate", all_packages=True).packages["api"].context
    assert (ctx.properties["region"], ctx.properties["team"]) == ("eu", "api")


def test_workspace_section_only_at_root(tmp_path: Path, write: Write) -> None:
    write(
        "pyproject.toml",
        '[project]\nname = "root"\nversion = "1"\n[tool.uv.workspace]\nmembers = ["svc/*"]\n',
    )
    write(
        "svc/api/pyproject.toml",
        '[project]\nname = "api"\nversion = "1"\n[tool.dockwriter.workspace]\nskip = []\n',
    )
    with pytest.raises(ConfigError, match="only allowed at the workspace root"):
        Workspace.load(tmp_path)
