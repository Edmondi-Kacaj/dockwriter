from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

import dockwriter
from dockwriter.core.errors import ConfigError

from .test_cli import cli

Write = Callable[[str, str], Path]

CONFIG = """
[project]
name = "app"
version = "1.0"

[tool.dockwriter.properties]
postgres_version = "16"
env = "dev"

[tool.dockwriter.workspace.profiles.prod]
properties = { postgres_version = "17.2", env = "prod" }
skip = ["python.*"]

[tool.dockwriter.profiles.prod]
properties = { env = "production" }   # the package's own profile wins

[tool.dockwriter.profiles.eu]
properties = { region = "eu-west-1" }

[tool.dockwriter.compose]
enabled = true

[tool.dockwriter.compose.services.db]
image = "postgres:${postgres_version}"
environment = { ENV = "${env}", REGION = "${region}" }
"""


def _db(root: Path) -> dict:  # type: ignore[type-arg]
    data = yaml.safe_load((root / "target/compose.yaml").read_text())
    return data["services"]["db"]  # type: ignore[no-any-return]


def test_without_profile(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", CONFIG)
    dockwriter.run("render", path=tmp_path)
    assert _db(tmp_path) == {
        "image": "postgres:16",
        "environment": {"ENV": "dev", "REGION": "${region}"},
    }


def test_profiles_override_properties(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", CONFIG)
    dockwriter.run("render", path=tmp_path, profiles=["prod", "eu"])
    assert _db(tmp_path) == {
        "image": "postgres:17.2",
        "environment": {"ENV": "production", "REGION": "eu-west-1"},
    }
    props = dockwriter.properties(path=tmp_path, profiles=["prod", "eu"])
    assert props["profiles"].value == "prod,eu"
    assert props["postgres_version"].source == "profile"


def test_set_still_wins(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", CONFIG)
    dockwriter.run(
        "render", path=tmp_path, profiles=["prod"], properties={"postgres_version": "18"}
    )
    assert _db(tmp_path)["image"] == "postgres:18"


def test_profile_skips_and_cli_and_env(
    tmp_path: Path, write: Write, monkeypatch: pytest.MonkeyPatch
) -> None:
    write("pyproject.toml", CONFIG + "\n[tool.ruff]\n")
    assert "python.lint" in cli(tmp_path, "plan", "validate").out
    out = cli(tmp_path, "plan", "validate", "-P", "prod", "--all-steps").out
    assert "- python.lint" in out
    monkeypatch.setenv("DOCKWRITER_PROFILES", "prod")
    assert "- python.lint" in cli(tmp_path, "plan", "validate", "--all-steps").out


def test_unknown_profile(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", CONFIG)
    with pytest.raises(ConfigError, match=r"Unknown profile.*staging.*Profiles: eu, prod"):
        dockwriter.plan(path=tmp_path, profiles=["staging"])
