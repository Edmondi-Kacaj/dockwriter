

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import CargoPackConfigError
from cargo_pack.operations.base import BaseOperation


class RemoveOperation(BaseOperation):
    op_type = "remove"

    def validate(self, ctx: BuildContext) -> None:
        """Validate the remove operation configuration.

        Raises CargoPackConfigError if the configuration is invalid.
        """
        if "target" not in self.spec and "path" not in self.spec:
            raise CargoPackConfigError(
                f"[{ctx.project_name}] 'remove' operation requires 'target' or 'path'"
            )

    def execute(self, ctx: BuildContext) -> list[str]:
        """Execute the remove operation.

        Returns a list of removed paths.
        """
        raw = self.spec.get("target") or self.spec.get("path")
        assert raw is not None, "Remove operation requires 'target' or 'path'"
        path = ctx.resolve_target_path(raw)
        if not path.exists():
            return []

        if ctx.dry_run:
            return [str(path)]

        try:
            if path.is_dir():
                import shutil
                shutil.rmtree(path)
            else:
                path.unlink()
            return [str(path)]
        except OSError as exc:
            from cargo_pack.exceptions import LifecycleError
            raise LifecycleError(
                f"[{ctx.project_name}] Failed removing '{path}': {exc}"
            ) from exc
