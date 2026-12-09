from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from dockwriter.info.base import Info, InfoProvider

if TYPE_CHECKING:
    from dockwriter.workspace.package import Package


@dataclass(frozen=True)
class GitInfo(Info):
    """Git facts. Empty values when git is missing or this isn't a repository.

    Properties: ``git.branch``, ``git.commit``, ``git.short_commit``,
    ``git.tag``, ``git.dirty``.
    """

    namespace: ClassVar[str] = "git"

    branch: str = ""
    commit: str = ""
    short_commit: str = ""
    tag: str = ""
    """Closest tag reachable from HEAD."""
    dirty: bool = False
    """Whether the working directory has uncommitted changes."""


def run_git(repo_dir: Path, *args: str) -> str:
    """Run a git command and return stdout, or "" if git is missing or fails."""
    try:
        res = subprocess.run(
            ["git", *args], cwd=str(repo_dir), capture_output=True, text=True, check=True
        )
    except (subprocess.CalledProcessError, OSError):
        return ""
    return res.stdout.strip()


class GitInfoProvider(InfoProvider):
    name = "git"

    def collect(self, package: Package) -> GitInfo:
        root = package.root
        commit = run_git(root, "rev-parse", "HEAD")
        return GitInfo(
            branch=run_git(root, "rev-parse", "--abbrev-ref", "HEAD"),
            commit=commit,
            short_commit=commit[:7],
            tag=run_git(root, "describe", "--tags", "--abbrev=0"),
            dirty=bool(run_git(root, "status", "--porcelain")),
        )
