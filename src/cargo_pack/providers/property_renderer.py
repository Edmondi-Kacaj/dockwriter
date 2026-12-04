from __future__ import annotations

from typing import Any

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import CargoPackConfigError
from cargo_pack.properties import render_properties_text


class PropertyTemplateRenderer:
    name = "property-renderer"

    def _props(self, ctx: BuildContext) -> dict[str, Any]:
        p: dict[str, Any] = dict(ctx.variables)
        for pkg_name, img_ref in ctx.artifacts.get("workspace_images", {}).items():
            p[f"images.{pkg_name}"] = img_ref
        if "primary_image" in ctx.artifacts:
            p["image.ref"] = ctx.artifacts["primary_image"]
        if "pinned_image_ref" in ctx.artifacts:
            p["image.pinned_ref"] = ctx.artifacts["pinned_image_ref"]
        if "image_digest" in ctx.artifacts:
            p["image.digest"] = ctx.artifacts["image_digest"]
        return p

    def validate(self, ctx: BuildContext) -> None:
        props = self._props(ctx)
        required = ctx.config.get("required_props", [])
        missing = [
            k for k in required if k not in props or props[k] in (None, "")]
        if missing:
            raise CargoPackConfigError(
                f"[{ctx.project_name}] Missing required properties: {', '.join(missing)}"
            )
        for src_rel in ctx.config.get("templates", {}):
            src_path = ctx.resolve_path(src_rel)
            if not src_path.is_file():
                raise CargoPackConfigError(
                    f"[{ctx.project_name}] Template not found: {src_path}")

    def render(self, ctx: BuildContext) -> None:
        templates: dict[str, str] = ctx.config.get("templates", {})
        if not templates:
            return

        ctx.target_dir.mkdir(parents=True, exist_ok=True)
        props = self._props(ctx)
        strict = bool(ctx.config.get("strict_props", False))
        rendered: list[str] = []

        for src_rel, dest_rel in templates.items():
            src_path = ctx.resolve_path(src_rel)
            dest_path = ctx.resolve_target_path(dest_rel)
            dest_path.parent.mkdir(parents=True, exist_ok=True)

            raw = src_path.read_text(encoding="utf-8")
            out = render_properties_text(raw, props, strict=strict)
            if not ctx.dry_run:
                dest_path.write_text(out, encoding="utf-8")
            rendered.append(str(dest_path))

        ctx.artifacts["rendered_files"] = rendered
