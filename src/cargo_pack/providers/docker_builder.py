from __future__ import annotations

from pathlib import Path

import docker
from docker.errors import APIError, BuildError, DockerException

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import CargoPackConfigError, LifecycleError
from cargo_pack.properties import render_properties_text


class DockerImageBuilder:
    name = "docker-builder"

    def _resolve_dockerfile(self, ctx: BuildContext) -> Path:
        d_cfg = ctx.config.get("docker", {})
        if d_cfg.get("dockerfile"):
            return ctx.resolve_path(d_cfg["dockerfile"])
        staged = ctx.target_dir / "Dockerfile"
        if staged.is_file() or d_cfg.get("enabled", False):
            return staged
        return (ctx.project_root / "Dockerfile").resolve()

    def _compute_tags(self, ctx: BuildContext) -> list[str]:
        d_cfg = ctx.config.get("docker", {})
        reg_cfg = ctx.config.get("registry", {})

        repo_name = (
            d_cfg.get("image_name")
            or reg_cfg.get("repository")
            or ctx.project_name
        )
        registry_url = (reg_cfg.get("url") or "").strip().strip("/")
        base_image = f"{registry_url}/{repo_name}" if registry_url else repo_name

        raw_tags = d_cfg.get("tags") or ["${project.version}"]
        props = {
            **ctx.variables,
            "version": ctx.project_version,
            "name": ctx.project_name,
        }
        return [
            f"{base_image}:{render_properties_text(str(t), props, strict=False)}"
            for t in raw_tags
        ]

    def validate(self, ctx: BuildContext) -> None:
        d_cfg = ctx.config.get("docker", {})
        if not d_cfg.get("enabled", False):
            return

        templates = ctx.config.get("templates", {})
        has_dockerfile_template = any(
            Path(dest).name == "Dockerfile" for dest in templates.values()
        )
        explicit_df = (
            ctx.resolve_path(d_cfg["dockerfile"])
            if d_cfg.get("dockerfile")
            else None
        )
        staged_df = ctx.target_dir / "Dockerfile"
        root_df = (ctx.project_root / "Dockerfile").resolve()

        if (
            not has_dockerfile_template
            and not (explicit_df and explicit_df.is_file())
            and not staged_df.is_file()
            and not root_df.is_file()
        ):
            raise CargoPackConfigError(
                f"[{ctx.project_name}] No Dockerfile template configured or Dockerfile found."
            )

    def build(self, ctx: BuildContext) -> None:
        d_cfg = ctx.config.get("docker", {})
        if not d_cfg.get("enabled", False):
            return

        refs = self._compute_tags(ctx)
        ctx.artifacts["image_tags"] = refs
        ctx.artifacts["primary_image"] = refs[0]
        if ctx.dry_run:
            return

        df_path = self._resolve_dockerfile(ctx)
        if not df_path.is_file():
            raise LifecycleError(
                f"[{ctx.project_name}] Dockerfile not found: {df_path}"
            )

        build_ctx = ctx.resolve_path(d_cfg.get("context", "."))
        platform = d_cfg.get("platform")
        build_args = {
            k: str(v) for k, v in d_cfg.get("build_args", {}).items()
        }

        try:
            client = docker.from_env()
            kwargs: dict[str, object] = {
                "path": str(build_ctx),
                "dockerfile": str(df_path),
                "tag": refs[0],
                "buildargs": build_args or None,
                "rm": True,
            }
            if platform:
                kwargs["platform"] = platform

            image, _ = client.images.build(**kwargs)  # type: ignore[arg-type]
            for extra_ref in refs[1:]:
                if ":" in extra_ref:
                    repo, tag = extra_ref.rsplit(":", 1)
                    image.tag(repo, tag=tag)
            ctx.artifacts["image_id"] = image.id
        except (DockerException, APIError, BuildError) as exc:
            raise LifecycleError(
                f"[{ctx.project_name}] Docker build failed: {exc}"
            ) from exc