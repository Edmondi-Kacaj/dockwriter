

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import CargoPackConfigError, LifecycleError
from cargo_pack.operations.base import BaseOperation


class MkdirOperation(BaseOperation):
    op_type = "mkdir"

    def validate(self, ctx: BuildContext) -> None:
        if "path" not in self.spec and "dest" not in self.spec:
            raise CargoPackConfigError(
                f"[{ctx.project_name}] 'mkdir' requires 'path' or 'dest'")

    def execute(self, ctx: BuildContext) -> list[str]:
        raw = self.spec.get("path") or self.spec.get("dest")
        assert raw is not None, "Mkdir operation requires 'path' or 'dest'"
        p = ctx.resolve_target_path(raw)
        if ctx.dry_run:
            return [str(p)]
        try:
            p.mkdir(parents=True, exist_ok=True)
            return [str(p)]
        except OSError as exc:
            raise LifecycleError(
                f"[{ctx.project_name}] Failed creating directory '{p}': {exc}"
            ) from exc
