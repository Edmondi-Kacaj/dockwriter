
from __future__ import annotations

import shutil

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import CargoPackConfigError, LifecycleError
from cargo_pack.operations.base import BaseOperation


class CopyOperation(BaseOperation):
    """Operation to copy files or directories."""

    opt_type = "copy"

    def validate(self, ctx: BuildContext) -> None:
        """Validate the copy operation.

        Args:
            ctx: The build context.

        Raises:
            CargoPackConfigError: If the operation is not properly configured.
        """
        # Implement validation logic here
        if "src" not in self.spec:
            raise CargoPackConfigError(
                f"[{ctx.project_name}] 'copy' operation requires 'src'")
        src = ctx.resolve_path(self.spec["src"])

        if self.required and not src.exists():
            raise CargoPackConfigError(
                f"[{ctx.project_name}] 'copy' operation missing {src} source")

    def execute(self, ctx: BuildContext) -> list[str]:
        """Execute the copy operation.

        Args:
            ctx: The build context.

        Returns:
            A list of copied file paths.
        """
        src = ctx.resolve_path(self.spec["src"])
        if not src.exists():
            return []

        dest_rel = self.spec.get("dest", src.name)
        dest = ctx.resolve_path(dest_rel)

        if ctx.dry_run:
            return [str(dest)]

        try:
            if src.is_dir():
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(src, dest)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
            return [str(dest)]
        except OSError as exc:
            raise LifecycleError(
                f"[{ctx.project_name}] Failed copying '{src}' -> '{dest}': {exc}"
            ) from exc
