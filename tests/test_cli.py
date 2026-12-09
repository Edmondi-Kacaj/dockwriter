from __future__ import annotations

import io
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from dockwriter.cli import App, Command
from dockwriter.config.loader import read_manifest
from dockwriter.registry import Registry

from .helpers import APP

Write = Callable[[str, str], Path]
PY = sys.executable.replace("\\", "/")

TOUCH = f"""
[[tool.dockwriter.steps]]
name = "touch"
phase = "build"
run = ["{PY}", "-c", "open('target/built.txt', 'w').write('yes')"]
"""

FAIL = f"""
[[tool.dockwriter.steps]]
name = "tests"
phase = "validate"
run = ["{PY}", "-c", "raise SystemExit(4)"]
"""


class Result:
    def __init__(self, code: int, out: str, err: str) -> None:
        self.code, self.out, self.err = code, out, err

    def json(self) -> Any:
        return json.loads(self.out)


def cli(directory: Path, *argv: str, registry: Registry | None = None) -> Result:
    out, err = io.StringIO(), io.StringIO()
    app = App(registry, stdout=out, stderr=err)
    code = app.main(["-C", str(directory), "--color", "never", *argv])
    return Result(code, out.getvalue(), err.getvalue())


def test_phase_shortcut_runs_and_reports(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + TOUCH)
    r = cli(tmp_path, "build")
    assert r.code == 0, r.err
    assert (tmp_path / "target/built.txt").read_text() == "yes"
    assert "▸ app 1.2.0" in r.err
    assert "✓ build     touch" in r.err
    assert r.out == ""


def test_run_json(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + TOUCH)
    data = cli(tmp_path, "run", "build", "--json", "-q").json()
    assert data["ok"] is True
    pkg = data["packages"][0]
    assert pkg["name"] == "app" and pkg["status"] == "ok"
    assert [(s["name"], s["status"]) for s in pkg["steps"]] == [
        ("core.check-config", "ok"),
        ("touch", "ok"),
    ]


def test_failing_step_exit_code_and_json(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + FAIL)
    r = cli(tmp_path, "validate", "--json")
    assert r.code == 1
    assert "error: [app] Step 'tests' failed" in r.err
    assert "✗ validate  tests" in r.err
    steps = r.json()["packages"][0]["steps"]
    assert steps[-1]["status"] == "failed" and "code 4" in steps[-1]["error"]


def test_config_error_exit_code(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + "[tool.dockwriter.dokcer]\n")
    r = cli(tmp_path, "validate")
    assert r.code == 2
    assert "dokcer" in r.err


def test_usage_errors_and_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli(tmp_path, "no-such-command").code == 2
    assert cli(tmp_path, "--version").code == 0
    assert capsys.readouterr().out.startswith("dockwriter ")


def test_global_options_after_the_command(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + TOUCH)
    out, err = io.StringIO(), io.StringIO()
    code = App(stdout=out, stderr=err).main(["build", "-q", "-C", str(tmp_path)])
    assert code == 0
    assert err.getvalue() == ""


def test_keep_going_builds_independent_packages(tmp_path: Path, write: Write) -> None:
    write(
        "pyproject.toml",
        '[project]\nname = "root"\nversion = "1"\n[tool.uv.workspace]\nmembers = ["svc/*"]\n',
    )
    write("svc/a/pyproject.toml", '[project]\nname = "a"\nversion = "1"\n' + FAIL)
    write(
        "svc/b/pyproject.toml",
        '[project]\nname = "b"\nversion = "1"\n[tool.dockwriter]\ndepends_on = ["a"]\n',
    )
    write("svc/c/pyproject.toml", '[project]\nname = "c"\nversion = "1"\n' + TOUCH)

    r = cli(tmp_path, "build", "--all", "--keep-going", "--json")
    assert r.code == 1
    statuses = {p["name"]: p["status"] for p in r.json()["packages"]}
    assert statuses == {"a": "failed", "b": "skipped", "c": "ok"}
    assert "1 package(s) failed: a" in r.err
    assert "b skipped: depends on a, which failed" in r.err

    r = cli(tmp_path, "build", "--all", "--json")  # default: stop at the first failure
    assert {p["name"]: p["status"] for p in r.json()["packages"]} == {"a": "failed"}


def test_plan_json(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + TOUCH)
    data = cli(tmp_path, "plan", "build", "--json").json()
    build = data[0]["phases"]["build"]
    assert {"name": "touch", "status": "run", "provider": "shell"}.items() <= build[-1].items()


def test_packages(tmp_path: Path, write: Write) -> None:
    write("dockwriter.toml", "[dockwriter.workspace]\n")  # marks the root
    write("a/dockwriter.toml", 'depends_on = ["b"]\n[package]\nname = "a"\nversion = "1"\n')
    write("b/dockwriter.toml", '[package]\nname = "b"\nversion = "2"\n')
    r = cli(tmp_path / "a", "packages")
    lines = r.out.splitlines()
    assert lines[1].startswith("  b ") and lines[2].startswith("* a ")
    assert "depends on b" in lines[2]
    data = cli(tmp_path, "packages", "--json").json()
    assert [p["name"] for p in data["packages"]] == ["b", "a"]


def test_properties(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + '[tool.dockwriter.properties]\nregion = "eu"\n')
    r = cli(tmp_path, "properties", "project.*", "region", "--set", "region=us")
    assert "project.name    = app  (info)" in r.out
    assert "region          = us  (cli)" in r.out
    assert "git." not in r.out
    data = cli(tmp_path, "properties", "--json").json()
    assert data["region"] == {"value": "eu", "source": "config"}


def test_plugins_json(tmp_path: Path) -> None:
    data = cli(tmp_path, "plugins", "--json").json()
    cli_plugin = next(p for p in data if p["name"] == "cli")
    assert {"run", "build", "plan", "init"} <= set(cli_plugin["commands"])


def test_init_pyproject(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", '[project]\nname = "app"\nversion = "1"\n')
    write("Dockerfile", "FROM scratch\n")
    assert cli(tmp_path, "init", "--print").out.startswith("[tool.dockwriter]")
    assert "tool.dockwriter" not in (tmp_path / "pyproject.toml").read_text()

    assert cli(tmp_path, "init").code == 0
    manifest = read_manifest(tmp_path)
    assert manifest.config["docker"] == {"enabled": True, "tags": ["${project.version}", "latest"]}
    assert cli(tmp_path, "plan").code == 0

    again = cli(tmp_path, "init")
    assert again.code == 2 and "already configured" in again.err


def test_init_without_pyproject(tmp_path: Path) -> None:
    folder = tmp_path / "frontend"
    folder.mkdir()
    assert cli(folder, "init").code == 0
    manifest = read_manifest(folder)
    assert (manifest.name, manifest.version, manifest.has_config) == ("frontend", "0.1.0", True)
    assert "docker" not in manifest.config


def test_init_detects_the_project(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", '[project]\nname = "app"\nversion = "1"\n\n[tool.ruff]\n')
    write("uv.lock", "")
    write("Dockerfile", "FROM scratch\n")
    write("tests/test_x.py", "")
    result = cli(tmp_path, "init", "--registry", "ghcr.io/acme")
    assert "Found: uv project, Dockerfile, tests, ruff" in result.err
    config = read_manifest(tmp_path).config
    assert config["registry"] == {"enabled": True, "url": "ghcr.io/acme"}
    assert "python" not in config  # shown commented out: the defaults already fit
    assert '# toolchain = "uv"' in (tmp_path / "pyproject.toml").read_text()


def test_init_configures_a_uv_workspace(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", '[tool.uv.workspace]\nmembers = ["svc/*"]\n')
    write("svc/api/pyproject.toml", '[project]\nname = "api"\nversion = "1"\n')
    write("svc/api/Dockerfile", "FROM scratch\n")
    write("svc/lib/pyproject.toml", '[project]\nname = "lib"\nversion = "1"\n')
    assert cli(tmp_path, "init").code == 0
    assert set(read_manifest(tmp_path).config) == {"workspace"}
    assert read_manifest(tmp_path / "svc/api").config["docker"]["enabled"] is True
    assert "docker" not in read_manifest(tmp_path / "svc/lib").config
    names = cli(tmp_path, "packages", "--json").json()
    assert {p["name"] for p in names["packages"]} == {"api", "lib"}


def test_plugins_can_add_commands(tmp_path: Path) -> None:
    class HelloCommand(Command):
        name = "hello"
        help = "Say hello"

        def add_arguments(self, parser):  # type: ignore[no-untyped-def]
            parser.add_argument("who")

        def run(self, args, app):  # type: ignore[no-untyped-def]
            app.console.out(f"hello {args.who}")
            return 0

    registry = Registry.with_plugins()
    registry.register_command(HelloCommand)
    assert cli(tmp_path, "hello", "you", registry=registry).out == "hello you\n"
