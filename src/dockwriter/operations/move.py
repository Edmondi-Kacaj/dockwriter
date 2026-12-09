from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from dockwriter.core.errors import LifecycleError
from dockwriter.operations.base import Operation

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class MoveOperation(Operation):
    """Move a file or folder within target/ (never your source files).

    ``{ type = "move", src = "wheels", dest = "docker/wheels" }``
    """

    op_type = "move"

    def validate(self, ctx: BuildContext) -> None:
        self.get(ctx, "src")
        self.get(ctx, "dest")

    def execute(self, ctx: BuildContext) -> list[Path]:
        src = ctx.paths.in_target(self.get(ctx, "src"))
        if not src.exists():
            if self.required:
                raise LifecycleError(f"[{ctx.name}] move source not found: {src}")
            return []
        dest = ctx.paths.in_target(self.get(ctx, "dest"))
        if ctx.dry_run:
            return [dest]
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
        except OSError as exc:
            raise LifecycleError(f"[{ctx.name}] Failed moving '{src}' -> '{dest}': {exc}") from exc
        return [dest]
