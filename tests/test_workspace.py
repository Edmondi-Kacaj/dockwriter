from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dockwriter.core.errors import ConfigError
from dockwriter.workspace import Workspace

Write = Callable[[str, str], Path]


def _uv_workspace(write: Write) -> None:
    write(
        "pyproject.toml",
        '[project]\nname = "root"\nversion = "0.1"\n'
        '[tool.uv.workspace]\nmembers = ["services/*"]\n',
    )
    for name in ("api", "worker"):
        write(
            f"services/{name}/pyproject.toml",
            f'[project]\nname = "{name}"\nversion = "1.0"\n[tool.dockwriter]\n',
        )


def test_discovers_members_and_manifests(tmp_path: Path, write: Write) -> None:
    _uv_workspace(write)
    write("frontend/dockwriter.toml", '[package]\nname = "web"\nversion = "2.0"\n')
    write(".venv/lib/dockwriter.toml", '[package]\nname = "ignored"\n')
    write("node_modules/x/dockwriter.toml", '[package]\nname = "ignored2"\n')
    ws = Workspace.load(tmp_path)
    assert sorted(ws.packages) == ["api", "web", "worker"]
    assert ws.packages["web"].version == "2.0"


def test_root_found_from_subfolders(tmp_path: Path, write: Write) -> None:
    _uv_workspace(write)
    (tmp_path / "services/api/src").mkdir(parents=True)
    assert Workspace.find_root(tmp_path / "services/api/src") == tmp_path


def test_single_project(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", '[project]\nname = "app"\nversion = "1"\n')
    (tmp_path / "src").mkdir()
    ws = Workspace.load(tmp_path / "src")
    assert list(ws.packages) == ["app"]
    assert [p.name for p in ws.select(cwd=tmp_path / "src")] == ["app"]


def test_select_from_outside_a_package_is_an_error(tmp_path: Path, write: Write) -> None:
    _uv_workspace(write)
    (tmp_path / "docs").mkdir()
    ws = Workspace.load(tmp_path)
    with pytest.raises(ConfigError, match="not inside a package"):
        ws.select(cwd=tmp_path / "docs")
    with pytest.raises(ConfigError, match="Unknown package"):
        ws.select(["nope"])


def test_dependency_order_and_cycles(tmp_path: Path, write: Write) -> None:
    write("a/dockwriter.toml", 'depends_on = ["b"]\n[package]\nname = "a"\nversion = "1"\n')
    write("b/dockwriter.toml", '[package]\nname = "b"\nversion = "1"\n')
    ws = Workspace.load(tmp_path)
    assert [p.name for p in ws.select(["a", "b"])] == ["b", "a"]

    write("b/dockwriter.toml", 'depends_on = ["a"]\n[package]\nname = "b"\nversion = "1"\n')
    with pytest.raises(ConfigError, match="Circular"):
        Workspace.load(tmp_path).select(["a", "b"])


def test_config_in_both_files_is_an_error(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", '[project]\nname = "app"\nversion = "1"\n[tool.dockwriter]\n')
    write("dockwriter.toml", 'target_dir = "out"\n')
    with pytest.raises(ConfigError, match="both"):
        Workspace.load(tmp_path)


def test_missing_version(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", '[project]\nname = "app"\n[tool.dockwriter]\n')
    with pytest.raises(ConfigError, match="Missing version"):
        Workspace.load(tmp_path)
    assert Workspace.load(tmp_path, version_override="9.9").packages["app"].version == "9.9"


def test_invalid_core_value(tmp_path: Path, write: Write) -> None:
    write(
        "pyproject.toml",
        '[project]\nname = "app"\nversion = "1"\n[tool.dockwriter]\ndepends_on = "api"\n',
    )
    with pytest.raises(ConfigError, match="depends_on"):
        Workspace.load(tmp_path)
