from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from dockwriter.core.errors import LifecycleError
from dockwriter.operations.base import Operation

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class MkdirOperation(Operation):
    """Create a folder inside target/. ``{ type = "mkdir", path = "logs" }``"""

    op_type = "mkdir"

    def validate(self, ctx: BuildContext) -> None:
        self.get(ctx, "path", "dest")

    def execute(self, ctx: BuildContext) -> list[Path]:
        path = ctx.paths.in_target(self.get(ctx, "path", "dest"))
        if ctx.dry_run:
            return [path]
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise LifecycleError(f"[{ctx.name}] Failed creating '{path}': {exc}") from exc
        return [path]
