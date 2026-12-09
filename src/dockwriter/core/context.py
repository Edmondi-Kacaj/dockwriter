from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, TypeVar

from dockwriter.core.artifacts import ArtifactStore
from dockwriter.core.paths import BuildPaths
from dockwriter.core.properties import PropertySet
from dockwriter.info.base import InfoBag

if TYPE_CHECKING:
    from pydantic import BaseModel

    from dockwriter.registry import Registry
    from dockwriter.workspace.package import Package
    from dockwriter.workspace.workspace import Workspace

    M = TypeVar("M", bound=BaseModel)


@dataclass
class BuildContext:
    """Everything a step needs while building one package."""

    package: Package
    workspace: Workspace
    paths: BuildPaths
    registry: Registry
    properties: PropertySet = field(default_factory=PropertySet)
    info: InfoBag = field(default_factory=InfoBag)
    artifacts: ArtifactStore = field(default_factory=ArtifactStore)
    upstream: dict[str, ArtifactStore] = field(default_factory=dict)
    """Artifacts of packages built earlier in the same run, by package name."""
    dry_run: bool = False
    log: logging.Logger = field(default_factory=lambda: logging.getLogger("dockwriter"))
    _sections: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def name(self) -> str:
        return self.package.name

    @property
    def version(self) -> str:
        return self.package.version

    def section(self, key: str, model: type[M]) -> M:
        """Validated config section ``[tool.dockwriter.<key>]`` (cached)."""
        cached = self._sections.get(key)
        if not isinstance(cached, model):
            cached = self.package.section(key, model)
            self._sections[key] = cached
        return cached

    def render(self, text: str, *, extra: dict[str, Any] | None = None) -> str:
        """Render ``${...}`` placeholders using this package's properties."""
        return self.properties.render(text, strict=self.package.core.strict_props, extra=extra)
