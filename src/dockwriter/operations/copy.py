from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from dockwriter.core.errors import ConfigError, LifecycleError
from dockwriter.core.paths import ensure_within
from dockwriter.operations.base import Operation

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class CopyOperation(Operation):
    """Copy a file or folder from the workspace into target/.

    ``{ type = "copy", src = "config/app.yaml", dest = "conf/app.yaml" }``
    (``src`` relative to the package, ``dest`` relative to target/, default: the source name)
    """

    op_type = "copy"

    def validate(self, ctx: BuildContext) -> None:
        src = ctx.paths.source(self.get(ctx, "src"))
        if self.required and not src.exists():
            raise ConfigError(f"[{ctx.name}] copy source not found: {src}")

    def execute(self, ctx: BuildContext) -> list[Path]:
        src = ensure_within(
            ctx.paths.source(self.get(ctx, "src")),
            ctx.paths.workspace_root,
            what=f"[{ctx.name}] copy src",
            allow_root=True,
        )
        if not src.exists():
            return []
        dest = ctx.paths.in_target(self.spec.get("dest") or src.name)
        if ctx.dry_run:
            return [dest]
        try:
            if src.is_dir():
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(src, dest)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
        except OSError as exc:
            raise LifecycleError(f"[{ctx.name}] Failed copying '{src}' -> '{dest}': {exc}") from exc
        return [dest]
