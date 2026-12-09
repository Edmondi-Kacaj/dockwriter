from __future__ import annotations

from typing import TYPE_CHECKING

from dockwriter.core.errors import ConfigError
from dockwriter.core.phases import Phase
from dockwriter.providers.base import Provider
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


RENAMED = {
    "python_package": "[tool.dockwriter.python] (enabled -> build)",
}
"""Old section names, to give a helpful error instead of 'unknown key'."""


class ConfigCheckStep(Step):
    """Reject unknown config sections (typos) and check required properties."""

    name = "core.check-config"
    phase = Phase.VALIDATE
    order = 0

    def check(self, ctx: BuildContext) -> None:
        unknown = sorted(set(ctx.package.core.extra_keys()) - ctx.registry.config_keys())
        renamed = {k: RENAMED[k] for k in unknown if k in RENAMED}
        if renamed:
            hints = ", ".join(
                f"[tool.dockwriter.{old}] is now {new}" for old, new in renamed.items()
            )
            raise ConfigError(f"[{ctx.name}] Renamed config: {hints}")
        if unknown:
            known = ", ".join(sorted(ctx.registry.config_keys()))
            raise ConfigError(
                f"[{ctx.name}] Unknown config key(s) in [tool.dockwriter]: {', '.join(unknown)}. "
                f"Known sections: {known}"
            )
        for provider in ctx.registry.providers.values():
            if provider.config_key and provider.config_model:
                ctx.section(provider.config_key, provider.config_model)

    def run(self, ctx: BuildContext) -> None:
        missing = [
            k for k in ctx.package.core.required_props if ctx.properties.get(k) in (None, "")
        ]
        if missing:
            raise ConfigError(f"[{ctx.name}] Missing required properties: {', '.join(missing)}")


class CoreProvider(Provider):
    name = "core"

    def steps(self, ctx: BuildContext) -> list[Step]:
        return [ConfigCheckStep(self)]
