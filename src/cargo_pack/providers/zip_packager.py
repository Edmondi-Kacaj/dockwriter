from __future__ import annotations

import zipfile
from pathlib import Path

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import LifecycleError
from cargo_pack.providers.property_renderer import PropertyTemplateRenderer


class ZipBundlePackager:
    name = "zip-packager"

    def package(self, ctx: BuildContext) -> None:
        zip_cfg = ctx.config.get("package", {}).get("zip", {})
        if not zip_cfg.get("enabled", False):
            return

        if zip_cfg.get("pin_image_ref", False) and ctx.artifacts.get("pinned_image_ref"):
            ctx.variables["image.ref"] = ctx.artifacts["pinned_image_ref"]
            if not ctx.dry_run and ctx.config.get("templates"):
                PropertyTemplateRenderer().render(ctx)

        ctx.dist_dir.mkdir(parents=True, exist_ok=True)
        archive_name = zip_cfg.get(
            "filename", f"{ctx.project_name}-{ctx.project_version}-release.zip"
        )
        zip_path = (ctx.dist_dir / archive_name).resolve()

        entries: list[tuple[Path, str]] = []

        for f_str in ctx.artifacts.get("rendered_files", []):
            p = Path(f_str)
            if p.is_file():
                try:
                    arc = p.relative_to(ctx.target_dir).as_posix()
                except ValueError:
                    arc = p.name
                entries.append((p, arc))

        for item in zip_cfg.get("include", []):
            if isinstance(item, str):
                src = ctx.resolve_target_path(item)
                if not src.exists():
                    src = ctx.resolve_path(item)
                arc_base = Path(item).name
            elif isinstance(item, dict):
                src = ctx.resolve_target_path(item["src"])
                if not src.exists():
                    src = ctx.resolve_path(item["src"])
                arc_base = item.get("dest", Path(item["src"]).name)
            else:
                continue

            if src.is_file():
                entries.append((src, Path(arc_base).as_posix()))
            elif src.is_dir():
                for child in sorted(src.rglob("*")):
                    if child.is_file():
                        rel = child.relative_to(src).as_posix()
                        entries.append((child, f"{arc_base}/{rel}".strip("/")))

        if ctx.dry_run:
            ctx.artifacts["bundle_path"] = str(zip_path)
            return

        try:
            with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
                seen: set[str] = set()
                for src_file, arcname in entries:
                    if arcname in seen:
                        continue
                    seen.add(arcname)
                    zf.write(src_file, arcname=arcname)
        except OSError as exc:
            raise LifecycleError(
                f"[{ctx.project_name}] Failed writing zip '{zip_path}': {exc}"
            ) from exc

        ctx.artifacts["bundle_path"] = str(zip_path)
