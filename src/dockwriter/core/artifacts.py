"""Typed build outputs.

Steps declare which artifact types they need and produce. The planner uses
that to order steps and to catch impossible requests (for example pushing an
image that no step in the run builds).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar, TypeVar

from dockwriter.core.errors import LifecycleError


@dataclass
class Artifact:
    """Base class for everything a step produces."""

    kind: ClassVar[str] = "artifact"

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly form: ``kind`` plus the fields (paths as strings)."""
        data: dict[str, Any] = {"kind": self.kind}
        for f in dataclasses.fields(self):
            data[f.name] = _plain(getattr(self, f.name))
        return data

    def __str__(self) -> str:
        return ", ".join(f"{k}={v}" for k, v in self.to_dict().items() if k != "kind")


def _plain(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    return value


@dataclass
class DockerImage(Artifact):
    """A Docker image built (and possibly pushed) for the package."""

    kind: ClassVar[str] = "docker-image"

    tags: list[str]
    image_id: str | None = None
    digest: str | None = None
    """Registry digest ref (``repo@sha256:...``) once pushed."""
    builder: str | None = None
    """The image builder that built it (``bake``, ``docker``...); push uses the same one."""
    platforms: list[str] = field(default_factory=list)

    @property
    def ref(self) -> str:
        """The primary tag, e.g. ``ghcr.io/acme/api:1.2.0``."""
        return self.tags[0]

    @property
    def pinned_ref(self) -> str:
        """The digest ref when pushed, otherwise the primary tag."""
        return self.digest or self.ref

    def to_dict(self) -> dict[str, Any]:
        return {**super().to_dict(), "ref": self.ref, "pinned_ref": self.pinned_ref}

    def __str__(self) -> str:
        return self.pinned_ref


@dataclass
class PythonDistributions(Artifact):
    """Wheels and sdists built for the package."""

    kind: ClassVar[str] = "python-distributions"

    directory: Path
    files: list[Path] = field(default_factory=list)


@dataclass
class RenderedFiles(Artifact):
    """Files written into target/ by templates and file operations."""

    kind: ClassVar[str] = "rendered-files"

    files: list[Path] = field(default_factory=list)


@dataclass
class ComposeFile(Artifact):
    """A Docker Compose file written into target/."""

    kind: ClassVar[str] = "compose-file"

    path: Path
    images: dict[str, str] = field(default_factory=dict)
    """Image ref of each service that dockwriter filled in, by service name."""
    pinned: bool = False
    """Whether the refs are registry digests (after publish)."""


@dataclass
class Bundle(Artifact):
    """A release archive."""

    kind: ClassVar[str] = "bundle"

    path: Path


A = TypeVar("A", bound=Artifact)


class ArtifactStore:
    """Holds the artifacts produced during one package's build, one per type."""

    def __init__(self) -> None:
        self._items: dict[type[Artifact], Artifact] = {}

    def put(self, artifact: Artifact) -> None:
        """Store an artifact, replacing any earlier one of the same type."""
        self._items[type(artifact)] = artifact

    def get(self, kind: type[A]) -> A | None:
        """Return the artifact of that type, or None."""
        item = self._items.get(kind)
        return item if isinstance(item, kind) else None

    def require(self, kind: type[A]) -> A:
        """Return the artifact of that type.

        Raises:
            LifecycleError: If no step produced it.
        """
        item = self.get(kind)
        if item is None:
            raise LifecycleError(f"No {kind.kind} artifact was produced in this run")
        return item

    def __contains__(self, kind: type[Artifact]) -> bool:
        return kind in self._items

    def all(self) -> list[Artifact]:
        """All stored artifacts."""
        return list(self._items.values())
