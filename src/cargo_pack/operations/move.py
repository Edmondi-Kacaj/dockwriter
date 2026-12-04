

import shutil

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import CargoPackConfigError, LifecycleError
from cargo_pack.operations.base import BaseOperation


class MoveOperation(BaseOperation):
    op_type = "move"

    def _resolve_source(self, ctx: BuildContext):
        src_target = ctx.resolve_target_path(self.spec["src"])
        if src_target.exists():
            return src_target
        return ctx.resolve_path(self.spec["src"])


    def validate(self, ctx: BuildContext) -> None:
        """Validate the move operation configuration.

        Raises CargoPackConfigError if the configuration is invalid.
        """
        if "src" not in self.spec or "dest" not in self.spec:
            raise CargoPackConfigError(
                f"[{ctx.project_name}] 'move' operation requires 'src' and 'dest'"
            )

        src = self._resolve_source(ctx)
        if self.required and not src.exists():
            raise CargoPackConfigError(
                f"[{ctx.project_name}] 'move' operation missing {src} source"
            )


    def execute(self, ctx: BuildContext) -> list[str]:
        """Execute the move operation.

        Returns a list of destination paths that were moved.

        Raises LifecycleError if the move operation fails.

        Example:
            move:
                src: path/to/source
                dest: path/to/destination
        """
        src = self._resolve_source(ctx)
        if not src.exists():
            return []
        dest = ctx.resolve_target_path(self.spec["dest"])
        if ctx.dry_run:
            return [str(dest)]

        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            return [str(dest)]
        except OSError as exc:
            raise LifecycleError(
                f"[{ctx.project_name}] Failed moving '{src}' -> '{dest}': {exc}"
            ) from exc