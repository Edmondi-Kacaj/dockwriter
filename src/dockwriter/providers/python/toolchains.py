"""Python toolchains: how to run tools, build and publish for one package.

- ``uv``: ``uv run``, ``uv build``, ``uv publish``. Picked when there is a
  uv.lock, a ``[tool.uv]`` section, or a uv workspace.
- ``poetry``: ``poetry run``, ``poetry build``, ``poetry publish``. Picked
  for ``[tool.poetry]`` or a poetry.lock.
- ``pip``: the project's virtualenv Python (``.venv``, ``$VIRTUAL_ENV``, or
  ``python3``) with ``-m pytest``, ``-m build`` and ``-m twine``.

Plugins add more (``Plugin.toolchains``), for example pdm or hatch.
"""

from __future__ import annotations

import os
import shutil
import sys
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from dockwriter.config.loader import load_toml

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext
    from dockwriter.workspace.package import Package


@dataclass
class PythonProject:
    """What a package's files say about it as a Python project."""

    root: Path
    workspace_root: Path
    pyproject: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, package: Package, workspace_root: Path) -> PythonProject:
        path = package.root / "pyproject.toml"
        return cls(package.root, workspace_root, load_toml(path) if path.is_file() else {})

    @property
    def tool(self) -> Mapping[str, Any]:
        tool = self.pyproject.get("tool", {})
        return tool if isinstance(tool, dict) else {}

    @property
    def workspace_tool(self) -> Mapping[str, Any]:
        """``[tool]`` of the workspace root's pyproject.toml (shared ruff/pytest config)."""
        if self.workspace_root == self.root:
            return self.tool
        path = self.workspace_root / "pyproject.toml"
        tool = load_toml(path).get("tool", {}) if path.is_file() else {}
        return tool if isinstance(tool, dict) else {}

    @property
    def is_python(self) -> bool:
        """A Python project: ``[project]``, ``[tool.poetry]``, or setup.py/setup.cfg."""
        return (
            "project" in self.pyproject
            or "poetry" in self.tool
            or (self.root / "setup.py").is_file()
            or (self.root / "setup.cfg").is_file()
        )

    def exists(self, *names: str) -> bool:
        """Whether any of these files is in the package or at the workspace root."""
        return any((d / n).exists() for d in (self.root, self.workspace_root) for n in names)

    def mentions(self, word: str) -> bool:
        """Whether pyproject.toml mentions ``word`` (a dependency, a tool section...)."""
        path = self.root / "pyproject.toml"
        return path.is_file() and word in path.read_text(encoding="utf-8")

    def poe_tasks(self) -> set[str]:
        """Tasks defined for poethepoet (``[tool.poe.tasks]``)."""
        tasks = self.tool.get("poe", {}).get("tasks", {})
        return set(tasks) if isinstance(tasks, dict) else set()

    def venv_python(self) -> Path | None:
        candidates = [self.root / ".venv", self.workspace_root / ".venv"]
        if os.environ.get("VIRTUAL_ENV"):
            candidates.append(Path(os.environ["VIRTUAL_ENV"]))
        for venv in candidates:
            for exe in ("bin/python", "Scripts/python.exe"):
                if (venv / exe).is_file():
                    return venv / exe
        return None


@dataclass
class PublishCommand:
    argv: list[str]
    env: dict[str, str] = field(default_factory=dict)


@dataclass
class PublishTarget:
    """Where to upload. A password without a username is an API token."""

    url: str | None = None
    username: str | None = None
    password: str | None = None
    directory: Path | None = None
    """The folder holding the built files."""
    skip_existing: bool = False
    """Skip files the index already has instead of failing."""
    check_url: str | None = None
    """The index's simple API, to see what it has (uv only). Default: from ``url``."""

    def simple_url(self) -> str:
        """``check_url``, or the simple API that usually goes with the upload URL."""
        if self.check_url:
            return self.check_url
        url = (self.url or "https://upload.pypi.org/legacy/").rstrip("/")
        if url.endswith("upload.pypi.org/legacy"):
            return "https://pypi.org/simple/"
        if url.endswith("test.pypi.org/legacy"):
            return "https://test.pypi.org/simple/"
        return url.removesuffix("/legacy") + "/simple/"


class Toolchain(ABC):
    """One way of working with a Python project."""

    name: ClassVar[str]
    description: ClassVar[str] = ""
    priority: ClassVar[int] = 100
    """``toolchain = "auto"`` tries detection in priority order (lower first)."""
    executable: ClassVar[str | None] = None
    """The program that must be on PATH (None: always available)."""

    @abstractmethod
    def detect(self, project: PythonProject) -> bool:
        """Whether the project's files say it uses this toolchain."""

    def available(self) -> bool:
        return self.executable is None or shutil.which(self.executable) is not None

    @abstractmethod
    def run(self, project: PythonProject, argv: list[str]) -> list[str]:
        """The command line that runs a tool (``pytest``...) in the project's environment."""

    @abstractmethod
    def build(self, project: PythonProject, out_dir: Path) -> list[str]:
        """The command line that builds wheel and sdist into ``out_dir``."""

    @abstractmethod
    def publish(
        self, project: PythonProject, files: list[Path], target: PublishTarget
    ) -> PublishCommand:
        """The command (and environment) that uploads ``files``."""


class UvToolchain(Toolchain):
    name = "uv"
    description = "uv run / uv build / uv publish"
    priority = 10
    executable = "uv"

    def detect(self, project: PythonProject) -> bool:
        if "uv" in project.tool or project.exists("uv.lock"):
            return True
        root = project.workspace_root / "pyproject.toml"
        return root.is_file() and "workspace" in load_toml(root).get("tool", {}).get("uv", {})

    def run(self, project: PythonProject, argv: list[str]) -> list[str]:
        return ["uv", "run", *argv]

    def build(self, project: PythonProject, out_dir: Path) -> list[str]:
        return ["uv", "build", "--no-sources", "--out-dir", str(out_dir)]

    def publish(
        self, project: PythonProject, files: list[Path], target: PublishTarget
    ) -> PublishCommand:
        env = {}
        if target.url:
            env["UV_PUBLISH_URL"] = target.url
        if target.username:
            env["UV_PUBLISH_USERNAME"] = target.username
            if target.password:
                env["UV_PUBLISH_PASSWORD"] = target.password
        elif target.password:
            env["UV_PUBLISH_TOKEN"] = target.password
        argv = ["uv", "publish"]
        if target.skip_existing:
            argv += ["--check-url", target.simple_url()]
        return PublishCommand([*argv, *(str(f) for f in files)], env)


class PoetryToolchain(Toolchain):
    name = "poetry"
    description = "poetry run / poetry build / poetry publish"
    priority = 20
    executable = "poetry"

    def detect(self, project: PythonProject) -> bool:
        return "poetry" in project.tool or project.exists("poetry.lock")

    def run(self, project: PythonProject, argv: list[str]) -> list[str]:
        return ["poetry", "run", *argv]

    def build(self, project: PythonProject, out_dir: Path) -> list[str]:
        return ["poetry", "build", "--output", str(out_dir)]

    def publish(
        self, project: PythonProject, files: list[Path], target: PublishTarget
    ) -> PublishCommand:
        # Poetry reads repositories and credentials from POETRY_* variables.
        repo = "dockwriter" if target.url else "pypi"
        env = {}
        if target.url:
            env["POETRY_REPOSITORIES_DOCKWRITER_URL"] = target.url
        if target.username:
            env[f"POETRY_HTTP_BASIC_{repo.upper()}_USERNAME"] = target.username
            if target.password:
                env[f"POETRY_HTTP_BASIC_{repo.upper()}_PASSWORD"] = target.password
        elif target.password:
            env[f"POETRY_PYPI_TOKEN_{repo.upper()}"] = target.password
        dist_dir = target.directory or (files[0].parent if files else project.root / "dist")
        argv = ["poetry", "publish", "--dist-dir", str(dist_dir)]
        if target.url:
            argv += ["--repository", repo]
        if target.skip_existing:
            argv.append("--skip-existing")
        return PublishCommand(argv, env)


# ``python -m <module>`` for tools whose module name differs from the command.
_MODULES = {"poe": "poethepoet"}


class PipToolchain(Toolchain):
    name = "pip"
    description = "The project's Python: python -m pytest / build / twine"
    priority = 90

    def detect(self, project: PythonProject) -> bool:
        return project.is_python

    def python(self, project: PythonProject) -> str:
        venv = project.venv_python()
        if venv is not None:
            return str(venv)
        return shutil.which("python3") or shutil.which("python") or sys.executable

    def run(self, project: PythonProject, argv: list[str]) -> list[str]:
        if not argv:
            return [self.python(project)]
        tool, *rest = argv
        if tool in ("python", "python3"):
            return [self.python(project), *rest]
        return [self.python(project), "-m", _MODULES.get(tool, tool), *rest]

    def build(self, project: PythonProject, out_dir: Path) -> list[str]:
        return [self.python(project), "-m", "build", "--outdir", str(out_dir)]

    def publish(
        self, project: PythonProject, files: list[Path], target: PublishTarget
    ) -> PublishCommand:
        env = {}
        if target.url:
            env["TWINE_REPOSITORY_URL"] = target.url
        if target.password:
            env["TWINE_USERNAME"] = target.username or "__token__"
            env["TWINE_PASSWORD"] = target.password
        elif target.username:
            env["TWINE_USERNAME"] = target.username
        argv = [self.python(project), "-m", "twine", "upload"]
        if target.skip_existing:
            argv.append("--skip-existing")
        argv += [str(f) for f in files]
        return PublishCommand(argv, env)


def pick_toolchain(toolchains: Mapping[str, Toolchain], project: PythonProject) -> Toolchain | None:
    """The first toolchain, by priority, whose files match the project."""
    for chain in sorted(toolchains.values(), key=lambda t: (t.priority, t.name)):
        if chain.detect(project):
            return chain
    return None


def context_project(ctx: BuildContext) -> PythonProject:
    return PythonProject.load(ctx.package, ctx.paths.workspace_root)
