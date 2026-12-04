

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class LifecyclePhase(StrEnum):
    """Enumeration of lifecycle phases for cargo-pack."""
    VALIDATE = "validate"
    RENDER = "render"
    BUILD = "build"
    PACKAGE = "package"
    PUBLISH = "publish"


DEFAULT_PHASES: list[LifecyclePhase] = [
    LifecyclePhase.VALIDATE,
    LifecyclePhase.RENDER,
    LifecyclePhase.BUILD,
    LifecyclePhase.PACKAGE,
    LifecyclePhase.PUBLISH,
]


@dataclass
class BuildContext:
    """Context for the build phase of cargo-pack."""

    project_name: str
    project_version: str
    project_root: Path
    workspace_root: Path
    target_dir: Path
    dist_dir: Path
    config: dict[str, Any]
    variables: dict[str, Any] = field(default_factory=dict)
    artifacts: dict[str, Any] = field(default_factory=dict)
    dry_run: bool = False

    def resolve_path(self, path_str: str | Path, base: Path | None = None) -> Path:
        """Resolve a path relative to the given base or the project root.
        Args:
            path_str: The path to resolve.
            base: The base path to resolve against. Defaults to the project root.

        Returns:
            The resolved absolute path.

        Examples:
            >>> context.resolve_path("src")
            PosixPath("/path/to/project/src")  # Example output
            >>> context.resolve_path("src", base=Path("/tmp"))
            PosixPath("/tmp/src")  # Example output

        
        """
        path=Path(path_str)
        if path.is_absolute():
            return path

        root= base if base is not None else self.project_root
        return (root / path).resolve()

    def resolve_relative_path(self, path_str: str | Path, base: Path | None = None) -> Path:
        """Resolve a path relative to the given base or the project root without making it absolute.
        Args:
            path_str: The path to resolve.
            base: The base path to resolve against. Defaults to the project root.

        Returns:
            The resolved relative path.

        Examples:
            >>> context.resolve_relative_path("src")
            PosixPath("src")  # Example output
            >>> context.resolve_relative_path("src", base=Path("/tmp"))
            PosixPath("/tmp/src")  # Example output
        """
        path = Path(path_str)
        if path.is_absolute():
            return path

        root = base if base is not None else self.project_root
        return root / path

    def resolve_target_path(self, rel_or_abs: str | Path) -> Path:
        """Resolve a path relative to the target directory.
        Args:
            rel_or_abs: The relative or absolute path to resolve.

        Returns:
            The resolved absolute path within the target directory.

        Examples:
            >>> context.resolve_target_path("build/output")
            PosixPath("/path/to/project/target/build/output")  # Example output
        """
        path = Path(rel_or_abs)
        if path.is_absolute():
            return path

        return (self.target_dir / path).resolve()