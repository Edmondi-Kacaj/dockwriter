"""Path safety helpers.

Everything that deletes, moves or writes files resolves its path through
these helpers, so a bad config value (for example ``target_dir = "."``) fails
with a clear error instead of deleting the project.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from dockwriter.core.errors import ConfigError


def is_within(path: Path, root: Path) -> bool:
    """Return True if ``path`` is ``root`` or inside it (after resolving)."""
    path = path.resolve()
    root = root.resolve()
    return path == root or root in path.parents


def ensure_within(path: Path, root: Path, *, what: str, allow_root: bool = False) -> Path:
    """Resolve ``path`` and check that it stays inside ``root``.

    Raises:
        ConfigError: If the path escapes ``root`` (or equals it when not allowed).
    """
    resolved = path.resolve()
    root_resolved = root.resolve()
    if resolved == root_resolved and not allow_root:
        raise ConfigError(f"{what} must not be the directory itself: {resolved}")
    if not is_within(resolved, root_resolved):
        raise ConfigError(f"{what} must be inside {root_resolved}, got {resolved}")
    return resolved


@dataclass(frozen=True)
class BuildPaths:
    """Where a package's sources live and where its build output goes."""

    root: Path
    workspace_root: Path
    target: Path
    dist: Path

    @classmethod
    def create(cls, root: Path, workspace_root: Path, target: str, dist: str) -> BuildPaths:
        """Build the paths for a package, checking that output stays inside it."""
        root = root.resolve()
        return cls(
            root=root,
            workspace_root=workspace_root.resolve(),
            target=ensure_within(root / target, root, what="target_dir"),
            dist=ensure_within(root / dist, root, what="dist_dir"),
        )

    def source(self, rel: str | Path) -> Path:
        """Resolve a path against the package folder (absolute paths unchanged)."""
        p = Path(rel)
        return p if p.is_absolute() else (self.root / p).resolve()

    def in_target(self, rel: str | Path) -> Path:
        """Resolve a path inside the target dir, refusing anything outside it."""
        return ensure_within(self.target / rel, self.target, what="path in target", allow_root=True)
