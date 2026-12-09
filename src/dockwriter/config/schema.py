"""Config schema.

The core keys are defined here. Each provider owns one more section (for
example ``docker``) with its own model, declared on the provider, so a plugin
adds config without touching this file. Unknown keys are errors, which
catches typos like ``[tool.dockwriter.dokcer]``.
"""

from __future__ import annotations

from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from dockwriter.core.errors import ConfigError


class SectionModel(BaseModel):
    """Base for config sections: unknown keys are rejected."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ProfileConfig(SectionModel):
    """``[tool.dockwriter.profiles.<name>]``: values for one environment or
    release, used when the profile is active (``-P <name>``)."""

    properties: dict[str, Any] = Field(default_factory=dict)
    """Properties that override ``properties`` while the profile is active."""
    skip: list[str] = Field(default_factory=list)
    """Extra steps to skip while the profile is active."""


class WorkspaceConfig(SectionModel):
    """``[tool.dockwriter.workspace]``: defaults for every package. Root only."""

    skip: list[str] = Field(default_factory=list)
    """Steps to skip in every package (names or globs)."""
    properties: dict[str, Any] = Field(default_factory=dict)
    """Properties for every package. A package's own ``properties`` win."""
    plugins: list[str] = Field(default_factory=list)
    """Local plugins for every package, relative to the root."""
    profiles: dict[str, ProfileConfig] = Field(default_factory=dict)
    """Profiles for every package. A package's own profile of the same name wins."""


class CoreConfig(SectionModel):
    """Keys that apply to every package, at the top of ``[tool.dockwriter]``."""

    model_config = ConfigDict(extra="allow", populate_by_name=True)

    target_dir: str = "target"
    dist_dir: str | None = None
    """Defaults to ``<target_dir>/dist``."""
    default_phases: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)
    required_props: list[str] = Field(default_factory=list)
    strict_props: bool = False
    properties: dict[str, Any] = Field(default_factory=dict)
    skip: list[str] = Field(default_factory=list)
    """Step names to skip for this package (e.g. ``["registry.push"]``)."""
    hooks: list[str] = Field(default_factory=lambda: ["dockwriter_hooks", "dockwriter_hooks.py"])
    """Hook files or folders of hook files, relative to the package. Missing ones are ignored."""
    plugins: list[str] = Field(default_factory=list)
    """Local plugins: a ``.py`` file, a folder of them, or an importable ``module``
    / ``module:attribute``. At the workspace root they apply to every package."""
    profiles: dict[str, ProfileConfig] = Field(default_factory=dict)
    """This package's profiles: ``-P prod`` uses ``[tool.dockwriter.profiles.prod]``."""
    workspace: WorkspaceConfig | None = None
    """Workspace-wide defaults. Only allowed at the workspace root."""

    @property
    def resolved_dist_dir(self) -> str:
        return self.dist_dir or f"{self.target_dir}/dist"

    def extra_keys(self) -> dict[str, Any]:
        """Keys that are not core keys (provider sections, or typos)."""
        return dict(self.model_extra or {})


M = TypeVar("M", bound=BaseModel)


def validate_section(model: type[M], data: Any, *, where: str) -> M:
    """Validate a config section, turning pydantic errors into a readable ConfigError."""
    try:
        return model() if data is None else model.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or '(section)'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ConfigError(f"{where}: {problems}") from exc
