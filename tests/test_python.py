from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dockwriter import Engine, RunOptions
from dockwriter.cli.main import main
from dockwriter.core.errors import ConfigError, LifecycleError
from dockwriter.providers.python import (
    PipToolchain,
    PoetryToolchain,
    PythonProject,
    Toolchain,
    UvToolchain,
)
from dockwriter.providers.python.toolchains import PublishTarget, pick_toolchain

from .helpers import APP, run

Write = Callable[[str, str], Path]
Calls = list[list[str]]


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> Calls:
    """Record commands instead of running them; every toolchain is "installed"."""
    recorded: Calls = []

    def fake(argv: list[str], **kwargs: object) -> int:
        recorded.append(list(argv))
        if "build" in argv:
            out = Path(argv[argv.index("--out-dir") + 1]) if "--out-dir" in argv else None
            if out:
                (out / "app-1.2.0-py3-none-any.whl").write_text("")
                (out / "app-1.2.0.tar.gz").write_text("")
        return 0

    monkeypatch.setattr("dockwriter.core.process.run_process", fake)
    monkeypatch.setattr(Toolchain, "available", lambda self: True)
    return recorded


def _plan(tmp_path: Path, *phases: str, **options: object) -> str:
    plans = Engine().plan(tmp_path, RunOptions(phases=list(phases), **options))  # type: ignore[arg-type]
    return "\n".join(p.describe() for p in plans)


def _project(tmp_path: Path) -> PythonProject:
    return PythonProject(tmp_path, tmp_path, {"project": {"name": "app"}})


# --- detection ---------------------------------------------------------------


def test_picks_uv_poetry_or_pip_by_files(tmp_path: Path) -> None:
    chains = {c.name: c for c in (UvToolchain(), PoetryToolchain(), PipToolchain())}
    assert pick_toolchain(chains, _project(tmp_path)).name == "pip"  # type: ignore[union-attr]
    (tmp_path / "poetry.lock").write_text("")
    assert pick_toolchain(chains, _project(tmp_path)).name == "poetry"  # type: ignore[union-attr]
    (tmp_path / "uv.lock").write_text("")
    assert pick_toolchain(chains, _project(tmp_path)).name == "uv"  # type: ignore[union-attr]
    not_python = PythonProject(tmp_path / "x", tmp_path / "x", {})
    (tmp_path / "x").mkdir()
    assert pick_toolchain({"pip": PipToolchain()}, not_python) is None


def test_member_of_uv_workspace_uses_uv(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[tool.uv.workspace]\nmembers = ['app']\n")
    member = PythonProject(tmp_path / "app", tmp_path, {"project": {"name": "app"}})
    (tmp_path / "app").mkdir()
    assert UvToolchain().detect(member)


def test_toolchain_commands(tmp_path: Path) -> None:
    p = _project(tmp_path)
    out = tmp_path / "dist"
    assert UvToolchain().run(p, ["pytest"]) == ["uv", "run", "pytest"]
    assert UvToolchain().build(p, out)[:3] == ["uv", "build", "--no-sources"]
    assert PoetryToolchain().run(p, ["pytest"]) == ["poetry", "run", "pytest"]
    assert PipToolchain().run(p, ["poe", "test"])[1:] == ["-m", "poethepoet", "test"]
    assert PipToolchain().build(p, out)[1:3] == ["-m", "build"]

    target = PublishTarget("https://example.test/simple", "me", "secret")
    uv = UvToolchain().publish(p, [out / "a.whl"], target)
    assert uv.env["UV_PUBLISH_PASSWORD"] == "secret"
    poetry = PoetryToolchain().publish(p, [out / "a.whl"], target)
    assert "--repository" in poetry.argv
    assert poetry.env["POETRY_REPOSITORIES_DOCKWRITER_URL"] == "https://example.test/simple"
    twine = PipToolchain().publish(p, [out / "a.whl"], target)
    assert twine.argv[1:4] == ["-m", "twine", "upload"]
    assert twine.env["TWINE_USERNAME"] == "me"


# --- checks ------------------------------------------------------------------


def test_lint_and_tests_on_by_default_when_detected(
    tmp_path: Path, write: Write, calls: Calls
) -> None:
    write("pyproject.toml", APP + "\n[tool.ruff]\nline-length = 100\n")
    write("uv.lock", "")
    write("tests/test_app.py", "def test_x(): pass\n")
    run(tmp_path, "build")
    assert ["uv", "run", "ruff", "check", "."] in calls
    assert ["uv", "run", "pytest"] in calls
    assert not any("mypy" in c for c in calls)  # typecheck is opt-in


def test_nothing_runs_without_tests_or_lint_config(
    tmp_path: Path, write: Write, calls: Calls
) -> None:
    write("pyproject.toml", APP)
    run(tmp_path, "build")
    assert calls == []


def test_poe_tasks_win(tmp_path: Path, write: Write, calls: Calls) -> None:
    write(
        "pyproject.toml",
        APP + '\n[tool.poe.tasks]\ntest = "pytest -x"\nlint = "ruff check src"\n',
    )
    write("poetry.lock", "")
    run(tmp_path, "build")
    assert calls == [["poetry", "run", "poe", "lint"], ["poetry", "run", "poe", "test"]]


def test_custom_commands_and_typecheck(tmp_path: Path, write: Write, calls: Calls) -> None:
    write(
        "pyproject.toml",
        APP
        + """
[tool.dockwriter.python]
toolchain = "uv"
typecheck = true
test_command = "pytest -q tests/${project.name}"
lint_command = ["uv", "run", "--frozen", "ruff", "check"]
lint = true
""",
    )
    run(tmp_path, "build")
    assert calls == [
        ["uv", "run", "--frozen", "ruff", "check"],
        ["uv", "run", "mypy", "."],
    ]  # test is "auto" and there are no tests

    write("tests/test_app.py", "def test_x(): pass\n")
    calls.clear()
    run(tmp_path, "build")
    assert calls[-1] == ["uv", "run", "pytest", "-q", "tests/app"]


def test_skip_per_run_workspace_and_package(tmp_path: Path, write: Write, calls: Calls) -> None:
    write("pyproject.toml", APP + "\n[tool.ruff]\n")
    write("tests/test_app.py", "")
    run(tmp_path, "build", skip=["python.test"])
    assert all("pytest" not in c for c in calls)

    calls.clear()
    assert main(["-C", str(tmp_path), "build", "--no-tests", "--no-lint"]) == 0
    assert calls == []

    write("pyproject.toml", APP + "\n[tool.ruff]\n\n[tool.dockwriter.python]\ntest = false\n")
    calls.clear()
    run(tmp_path, "build")
    assert len(calls) == 1
    assert calls[0][-3:] == ["ruff", "check", "."]


def test_failing_tests_stop_the_build(
    tmp_path: Path, write: Write, calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    write("pyproject.toml", APP)
    write("tests/test_app.py", "")
    monkeypatch.setattr("dockwriter.core.process.run_process", lambda argv, **kw: 1)
    with pytest.raises(LifecycleError, match=r"python\.test.*exited with code 1"):
        run(tmp_path, "build")


def test_no_tests_collected_is_ok(
    tmp_path: Path, write: Write, calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    write("pyproject.toml", APP + "\n[tool.pytest.ini_options]\n")
    monkeypatch.setattr("dockwriter.core.process.run_process", lambda argv, **kw: 5)
    run(tmp_path, "build")


def test_dry_run_runs_nothing(tmp_path: Path, write: Write, calls: Calls) -> None:
    write("pyproject.toml", APP + "\n[tool.ruff]\n")
    run(tmp_path, "build", dry_run=True)
    assert calls == []


def test_missing_toolchain_is_a_plan_error(
    tmp_path: Path, write: Write, monkeypatch: pytest.MonkeyPatch
) -> None:
    write("pyproject.toml", APP + "\n[tool.ruff]\n")
    write("uv.lock", "")
    monkeypatch.setattr(Toolchain, "available", lambda self: False)
    with pytest.raises(ConfigError, match="'uv' isn't installed"):
        _plan(tmp_path, "build")


def test_unknown_toolchain_and_non_python_package(
    tmp_path: Path, write: Write, calls: Calls
) -> None:
    write("pyproject.toml", APP + '\n[tool.dockwriter.python]\ntoolchain = "pdm"\nlint = true\n')
    with pytest.raises(ConfigError, match="Unknown Python toolchain 'pdm'"):
        _plan(tmp_path, "build")
    write("pyproject.toml", "[tool.dockwriter.python]\ntest = true\n")
    with pytest.raises(ConfigError, match="isn't a Python project"):
        _plan(tmp_path, "build", version="1.0")


def test_old_section_name_has_a_hint(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + "\n[tool.dockwriter.python_package]\nenabled = true\n")
    with pytest.raises(ConfigError, match=r"python_package\] is now \[tool.dockwriter.python\]"):
        _plan(tmp_path, "validate")


# --- build and publish -------------------------------------------------------


def test_build_and_publish(
    tmp_path: Path, write: Write, calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(
        "pyproject.toml",
        APP
        + """
[tool.dockwriter.python]
toolchain = "uv"
build = true
publish = true
publish_url = "https://example.test/legacy/"
password_env = "PYPI_TOKEN"
""",
    )
    monkeypatch.setenv("PYPI_TOKEN", "tok")
    result = run(tmp_path, "publish")
    dist = tmp_path / "target" / "dist"
    assert calls[0] == ["uv", "build", "--no-sources", "--out-dir", str(dist)]
    assert calls[1][:2] == ["uv", "publish"]
    assert str(dist / "app-1.2.0-py3-none-any.whl") in calls[1]
    assert result.ok


def test_publish_url_uses_properties(
    tmp_path: Path, write: Write, calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dockwriter.core import process

    envs: list[dict[str, str]] = []
    record = process.run_process  # the `calls` fake

    def fake(argv: list[str], **kwargs: object) -> int:
        envs.append(dict(kwargs.get("env") or {}))  # type: ignore[call-overload]
        return record(argv, **kwargs)  # type: ignore[no-any-return]

    monkeypatch.setattr("dockwriter.core.process.run_process", fake)
    write(
        "pyproject.toml",
        APP
        + """
[tool.dockwriter.properties]
index = "https://gitlab.example/api/v4/projects/7/packages/pypi"

[tool.dockwriter.python]
toolchain = "uv"
build = true
publish = true
publish_url = "${index}"
""",
    )
    run(tmp_path, "publish")
    assert calls[1][:2] == ["uv", "publish"]
    assert envs[1]["UV_PUBLISH_URL"] == "https://gitlab.example/api/v4/projects/7/packages/pypi"


@pytest.mark.parametrize(
    ("url", "simple"),
    [
        (None, "https://pypi.org/simple/"),
        ("https://test.pypi.org/legacy/", "https://test.pypi.org/simple/"),
        (
            "https://gitlab.com/api/v4/projects/7/packages/pypi",
            "https://gitlab.com/api/v4/projects/7/packages/pypi/simple/",
        ),
    ],
)
def test_skip_existing_check_url(url: str | None, simple: str) -> None:
    from dockwriter.providers.python.toolchains import PublishTarget

    assert PublishTarget(url=url).simple_url() == simple
    assert PublishTarget(url=url, check_url="https://x/simple/").simple_url() == "https://x/simple/"


def test_skip_existing(tmp_path: Path, write: Write, calls: Calls) -> None:
    write(
        "pyproject.toml",
        APP
        + """
[tool.dockwriter.python]
toolchain = "uv"
build = true
publish = true
skip_existing = true
""",
    )
    run(tmp_path, "publish")
    assert calls[1][:4] == ["uv", "publish", "--check-url", "https://pypi.org/simple/"]


def test_publish_with_nothing_built_fails(
    tmp_path: Path, write: Write, monkeypatch: pytest.MonkeyPatch
) -> None:
    write("pyproject.toml", APP + "\n[tool.dockwriter.python]\nbuild = true\npublish = true\n")
    monkeypatch.setattr("dockwriter.core.process.run_process", lambda argv, **kw: 0)
    monkeypatch.setattr(Toolchain, "available", lambda self: True)
    with pytest.raises(LifecycleError, match="Nothing to publish"):
        run(tmp_path, "publish")


def test_plugin_can_add_a_toolchain(tmp_path: Path, write: Write, calls: Calls) -> None:
    write(
        "build_plugins.py",
        """
from dockwriter.plugins import Plugin
from dockwriter.providers.python import Toolchain


class Pdm(Toolchain):
    name = "pdm"
    executable = "pdm"
    priority = 5

    def detect(self, project):
        return project.exists("pdm.lock")

    def run(self, project, argv):
        return ["pdm", "run", *argv]

    def build(self, project, out_dir):
        return ["pdm", "build", "-d", str(out_dir)]

    def publish(self, project, files, target):
        raise NotImplementedError


class PdmPlugin(Plugin):
    name = "pdm"
    toolchains = (Pdm,)
""",
    )
    write(
        "pyproject.toml",
        APP + '\nplugins = ["build_plugins.py"]\n\n[tool.ruff]\n',
    )
    write("pdm.lock", "")
    run(tmp_path, "validate")
    assert calls == [["pdm", "run", "ruff", "check", "."]]


def test_token_only_and_dist_dir(tmp_path: Path) -> None:
    p = _project(tmp_path)
    token = PublishTarget(password="pypi-tok", directory=tmp_path / "target/dist")
    assert UvToolchain().publish(p, [], token).env == {"UV_PUBLISH_TOKEN": "pypi-tok"}
    poetry = PoetryToolchain().publish(p, [], token)
    assert poetry.env == {"POETRY_PYPI_TOKEN_PYPI": "pypi-tok"}
    assert poetry.argv == ["poetry", "publish", "--dist-dir", str(tmp_path / "target/dist")]
    twine = PipToolchain().publish(p, [], token)
    assert twine.env == {"TWINE_USERNAME": "__token__", "TWINE_PASSWORD": "pypi-tok"}
