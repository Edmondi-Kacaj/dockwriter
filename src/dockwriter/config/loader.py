from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dockwriter.core.errors import ConfigError

MANIFEST_FILE = "dockwriter.toml"
"""Standalone config file, for folders without a pyproject.toml or that prefer one."""

TOOL_SECTION = "dockwriter"
"""Section name under ``[tool]`` in pyproject.toml."""


def load_toml(path: Path) -> dict[str, Any]:
    """Read a TOML file.

    Raises:
        ConfigError: If the file is missing or invalid.
    """
    if not path.is_file():
        raise ConfigError(f"Missing TOML file at: {path}")
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {path}: {exc}") from exc


@dataclass
class Manifest:
    """What one folder's pyproject.toml / dockwriter.toml say about the package."""

    directory: Path
    name: str | None = None
    version: str | None = None
    config: dict[str, Any] = field(default_factory=dict)
    has_config: bool = False
    """True if the folder has a ``[tool.dockwriter]`` section or a dockwriter.toml."""
    files: list[Path] = field(default_factory=list)


def read_manifest(directory: Path) -> Manifest:
    """Read name, version and dockwriter config for a folder.

    pyproject.toml provides ``[project]`` name/version and ``[tool.dockwriter]``.
    dockwriter.toml provides ``[package]`` name/version and the config, either
    as top-level keys or under ``[dockwriter]``. A folder may not configure
    dockwriter in both files.

    Raises:
        ConfigError: If both files contain dockwriter config.
    """
    m = Manifest(directory=directory.resolve())
    from_pyproject: dict[str, Any] | None = None
    from_manifest: dict[str, Any] | None = None

    pyproject = directory / "pyproject.toml"
    if pyproject.is_file():
        data = load_toml(pyproject)
        m.files.append(pyproject)
        project = data.get("project", {})
        m.name = project.get("name")
        m.version = project.get("version")
        tool = data.get("tool", {})
        if TOOL_SECTION in tool:
            from_pyproject = dict(tool[TOOL_SECTION])

    manifest = directory / MANIFEST_FILE
    if manifest.is_file():
        data = load_toml(manifest)
        m.files.append(manifest)
        pkg = data.get("package", {})
        m.name = pkg.get("name") or m.name
        m.version = pkg.get("version") or m.version
        section = data.get(TOOL_SECTION)
        from_manifest = (
            dict(section)
            if isinstance(section, dict)
            else {k: v for k, v in data.items() if k != "package"}
        )

    if from_pyproject is not None and from_manifest:
        raise ConfigError(
            f"{directory}: dockwriter is configured in both pyproject.toml and {MANIFEST_FILE}. "
            "Keep one."
        )
    m.config = from_manifest if from_manifest is not None else (from_pyproject or {})
    m.has_config = from_pyproject is not None or from_manifest is not None
    if m.version is not None:
        m.version = str(m.version)
    return m
