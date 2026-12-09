from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from dockwriter.config.loader import MANIFEST_FILE, load_toml, read_manifest
from dockwriter.config.schema import CoreConfig, WorkspaceConfig, validate_section
from dockwriter.core.errors import ConfigError
from dockwriter.core.paths import is_within
from dockwriter.workspace.package import Package

_SKIP_DIRS = {"node_modules", "target", "dist", "build", "__pycache__", "venv"}


def _has_manifest(directory: Path) -> bool:
    return (directory / "pyproject.toml").is_file() or (directory / MANIFEST_FILE).is_file()


def _declares_workspace(directory: Path) -> bool:
    if not _has_manifest(directory):
        return False
    try:
        pyproject = directory / "pyproject.toml"
        if pyproject.is_file() and "workspace" in load_toml(pyproject).get("tool", {}).get(
            "uv", {}
        ):
            return True
        return "workspace" in read_manifest(directory).config
    except ConfigError:
        return False  # an unrelated, broken file above the project


def _iter_manifest_dirs(root: Path) -> Iterator[Path]:
    """Yield folders containing dockwriter.toml, skipping hidden, venv and build
    folders, and nested workspaces (such as example projects), which have their own root."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if not d.startswith(".")
            and d not in _SKIP_DIRS
            and not _declares_workspace(Path(dirpath) / d)
        )
        if MANIFEST_FILE in filenames:
            yield Path(dirpath).resolve()


@dataclass
class Workspace:
    """A repository root and the packages inside it."""

    root: Path
    packages: dict[str, Package] = field(default_factory=dict)
    root_config: CoreConfig = field(default_factory=CoreConfig)
    """The root's ``[tool.dockwriter]``. Its ``hooks`` and ``plugins`` apply to every package."""

    @property
    def config(self) -> WorkspaceConfig:
        """``[tool.dockwriter.workspace]``: defaults for every package."""
        return self.root_config.workspace or WorkspaceConfig()

    # Discovery

    @staticmethod
    def find_root(start_dir: Path) -> Path:
        """Find the workspace root for ``start_dir``.

        The nearest ancestor that declares a workspace wins: a pyproject.toml
        with ``[tool.uv.workspace]``, or dockwriter config with a ``workspace``
        section. Otherwise the nearest ancestor with a pyproject.toml or
        dockwriter.toml, so running from a subfolder such as ``src/`` works.
        """
        current = start_dir.resolve()
        candidates = [current, *current.parents]
        for candidate in candidates:
            if _declares_workspace(candidate):
                return candidate
        for candidate in candidates:
            if _has_manifest(candidate):
                return candidate
        return current

    @classmethod
    def load(cls, start_dir: Path, *, version_override: str | None = None) -> Workspace:
        """Discover the workspace containing ``start_dir`` and all of its packages.

        A package is: the root (if it has dockwriter config, unless that is
        only a ``workspace`` section), every uv workspace member, and every folder
        with a dockwriter.toml. A root with no other packages is always the
        only package.

        Raises:
            ConfigError: If a package other than the root has a ``workspace`` section.
        """
        root = cls.find_root(start_dir)
        ws = cls(root=root)

        root_manifest = read_manifest(root)
        ws.root_config = validate_section(
            CoreConfig, root_manifest.config, where=f"{root} [tool.dockwriter]"
        )
        root_version = root_manifest.version
        members: list[Path] = []
        pyproject = root / "pyproject.toml"
        if pyproject.is_file():
            uv_ws = load_toml(pyproject).get("tool", {}).get("uv", {}).get("workspace", {})
            for pattern in uv_ws.get("members", []):
                members.extend(
                    m.resolve()
                    for m in sorted(root.glob(pattern))
                    if m.is_dir() and _has_manifest(m)
                )

        dirs: list[Path] = []
        only_workspace = set(root_manifest.config) == {"workspace"}
        if root_manifest.has_config and not only_workspace:
            dirs.append(root)
        dirs.extend(members)
        dirs.extend(d for d in _iter_manifest_dirs(root) if d != root or root in dirs)
        if not dirs and _has_manifest(root):
            dirs.append(root)

        for directory in dict.fromkeys(dirs):  # keep order, drop duplicates
            manifest = root_manifest if directory == root else read_manifest(directory)
            if directory != root and "workspace" in manifest.config:
                raise ConfigError(
                    f"{directory}: [tool.dockwriter.workspace] is only allowed at the "
                    f"workspace root ({root})"
                )
            name = manifest.name or directory.name
            version = version_override or manifest.version or root_version
            ws._add(Package.create(name, version, directory, manifest.config))
        return ws

    def _add(self, package: Package) -> None:
        existing = self.packages.get(package.name)
        if existing is not None and existing.root != package.root:
            raise ConfigError(
                f"Two packages are named '{package.name}': {existing.root} and {package.root}"
            )
        self.packages[package.name] = package

    # Selection

    def package_for_dir(self, directory: Path) -> Package | None:
        """The package whose folder contains ``directory`` (the deepest match)."""
        directory = directory.resolve()
        matches = [p for p in self.packages.values() if is_within(directory, p.root)]
        return max(matches, key=lambda p: len(p.root.parts)) if matches else None

    def select(
        self, names: list[str] | None = None, *, all_packages: bool = False, cwd: Path | None = None
    ) -> list[Package]:
        """Pick packages to build, in dependency order.

        Raises:
            ConfigError: For unknown names, or when ``cwd`` isn't inside a package.
        """
        if not self.packages:
            raise ConfigError(f"No packages found under {self.root}")
        available = ", ".join(sorted(self.packages))
        if names:
            unknown = [n for n in names if n not in self.packages]
            if unknown:
                raise ConfigError(
                    f"Unknown package(s): {', '.join(unknown)}. Available: {available}"
                )
            chosen = names
        elif all_packages:
            chosen = list(self.packages)
        else:
            current = self.package_for_dir(cwd or Path.cwd())
            if current is None:
                raise ConfigError(
                    f"{(cwd or Path.cwd()).resolve()} is not inside a package. "
                    f"Use -p <name> or --all. Available: {available}"
                )
            chosen = [current.name]
        return [self.packages[n] for n in self.dependency_order(chosen)]

    def dependency_order(self, names: list[str]) -> list[str]:
        """Order ``names`` so each package follows its ``depends_on`` packages.

        Raises:
            ConfigError: On a dependency cycle.
        """
        selected = set(names)
        ordered: list[str] = []
        visited: set[str] = set()
        visiting: set[str] = set()

        def visit(name: str) -> None:
            if name in visited:
                return
            if name in visiting:
                raise ConfigError(f"Circular depends_on involving '{name}'")
            visiting.add(name)
            deps = self.packages[name].core.depends_on
            for dep in sorted(d for d in deps if d in selected and d != name):
                visit(dep)
            visiting.remove(name)
            visited.add(name)
            ordered.append(name)

        for name in names:
            visit(name)
        return ordered
