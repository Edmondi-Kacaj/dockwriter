from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar

from dockwriter.info.base import Info, InfoProvider

if TYPE_CHECKING:
    from dockwriter.workspace.package import Package


@dataclass(frozen=True)
class ProjectInfo(Info):
    """Properties: ``project.name``, ``project.version``, ``project.path``."""

    namespace: ClassVar[str] = "project"

    name: str
    version: str
    path: str


class ProjectInfoProvider(InfoProvider):
    name = "project"

    def collect(self, package: Package) -> ProjectInfo:
        return ProjectInfo(name=package.name, version=package.version, path=str(package.root))
