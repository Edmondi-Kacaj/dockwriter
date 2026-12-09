from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import RootModel

from dockwriter.core.artifacts import RenderedFiles
from dockwriter.core.errors import ConfigError
from dockwriter.core.phases import Phase
from dockwriter.operations.base import Operation
from dockwriter.providers.base import ConfiguredProvider
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class OpsConfig(RootModel[list[dict[str, Any]]]):
    """``[[tool.dockwriter.ops]]``: a list of ``{ type = "...", ... }`` tables."""

    root: list[dict[str, Any]] = []


class RunOperationsStep(Step):
    name = "resources.operations"
    phase = Phase.RENDER
    order = 10
    produces = (RenderedFiles,)
    provider: ResourcesProvider

    def _ops(self, ctx: BuildContext) -> list[Operation]:
        ops = []
        for item in self.provider.config(ctx).root:
            if "type" not in item:
                raise ConfigError(f"[{ctx.name}] Each [[tool.dockwriter.ops]] entry needs a 'type'")
            ops.append(ctx.registry.operation(str(item["type"]))(item))
        return ops

    def enabled(self, ctx: BuildContext) -> bool:
        return bool(self.provider.config(ctx).root)

    def check(self, ctx: BuildContext) -> None:
        for op in self._ops(ctx):
            op.validate(ctx)

    def run(self, ctx: BuildContext) -> None:
        produced = []
        for op in self._ops(ctx):
            produced.extend(op.execute(ctx))
        files = ctx.artifacts.get(RenderedFiles) or RenderedFiles()
        files.files.extend(produced)
        ctx.artifacts.put(files)


class ResourcesProvider(ConfiguredProvider[OpsConfig]):
    """Runs file operations (copy, move, mkdir, remove) during render."""

    name = "resources"
    config_key = "ops"
    config_model = OpsConfig

    def steps(self, ctx: BuildContext) -> list[Step]:
        return [RunOperationsStep(self)]
