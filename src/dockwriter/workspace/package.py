from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from dockwriter.config.schema import CoreConfig, validate_section
from dockwriter.core.errors import ConfigError

M = TypeVar("M", bound=BaseModel)


@dataclass
class Package:
    """One buildable package (a uv workspace member, a project, or a dockwriter.toml folder)."""

    name: str
    version: str
    root: Path
    raw_config: dict[str, Any] = field(default_factory=dict)
    core: CoreConfig = field(default_factory=CoreConfig)

    @classmethod
    def create(
        cls, name: str, version: str | None, root: Path, raw_config: dict[str, Any]
    ) -> Package:
        """Create a package and validate its core config.

        Raises:
            ConfigError: If the version is missing or the config is invalid.
        """
        if not version:
            raise ConfigError(
                f"Missing version for '{name}'. Set [project].version, [package].version "
                "in dockwriter.toml, or pass --version."
            )
        core = validate_section(CoreConfig, raw_config, where=f"[{name}] [tool.dockwriter]")
        return cls(
            name=name, version=version, root=root.resolve(), raw_config=raw_config, core=core
        )

    def section(self, key: str, model: type[M]) -> M:
        """Validate and return one provider's config section (``[tool.dockwriter.<key>]``)."""
        return validate_section(
            model, self.raw_config.get(key), where=f"[{self.name}] [tool.dockwriter.{key}]"
        )

    def with_version(self, version: str) -> Package:
        """Return a copy with a different version (for ``--version``)."""
        return Package(self.name, version, self.root, self.raw_config, self.core)
