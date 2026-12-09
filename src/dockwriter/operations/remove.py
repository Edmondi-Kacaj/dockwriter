from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from dockwriter.core.errors import ConfigError, LifecycleError
from dockwriter.operations.base import Operation

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class RemoveOperation(Operation):
    """Delete a file or folder inside target/. ``{ type = "remove", path = "tmp" }``"""

    op_type = "remove"

    def validate(self, ctx: BuildContext) -> None:
        self.get(ctx, "path", "target")

    def execute(self, ctx: BuildContext) -> list[Path]:
        path = ctx.paths.in_target(self.get(ctx, "path", "target"))
        if path == ctx.paths.target:
            raise ConfigError(f"[{ctx.name}] remove path must not be target/ itself")
        if not path.exists():
            return []
        if ctx.dry_run:
            return [path]
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        except OSError as exc:
            raise LifecycleError(f"[{ctx.name}] Failed removing '{path}': {exc}") from exc
        return [path]
