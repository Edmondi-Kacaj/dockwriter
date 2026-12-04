from __future__ import annotations

from typing import Any

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import CargoPackConfigError
from cargo_pack.operations.base import BaseOperation
from cargo_pack.registry import ComponentRegistry, default_registry


class ResourceOperationsProvider:
    name = "resource-ops"

    def __init__(self, registry: ComponentRegistry = default_registry) -> None:
        self.registry = registry

    def _instantiate_ops(self, ctx: BuildContext) -> list[BaseOperation]:
        ops_cfg: list[dict[str, Any]] = ctx.config.get("ops", [])
        instances: list[BaseOperation] = []

        for item in ops_cfg:
            if not isinstance(item, dict) or "type" not in item:
                raise CargoPackConfigError(
                    f"[{ctx.project_name}] Each entry in [cargo.ops] must be a table with 'type'"
                )
            op_type = str(item["type"])
            op_cls = self.registry.get_operation_class(op_type)
            instances.append(op_cls(item))

        return instances

    def validate(self, ctx: BuildContext) -> None:
        for op in self._instantiate_ops(ctx):
            op.validate(ctx)

    def render(self, ctx: BuildContext) -> None:
        ops = self._instantiate_ops(ctx)
        if not ops:
            return

        affected: list[str] = []
        for op in ops:
            affected.extend(op.execute(ctx))
        ctx.artifacts["op_outputs"] = affected
