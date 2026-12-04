

import shutil
from pathlib import Path

from cargo_pack.config import (
    build_context,
    discover_workspace_packages,
    find_workspace_root,
    order_packages_by_dependency,
    parse_phases,
)
from cargo_pack.context import BuildContext, LifecyclePhase
from cargo_pack.discovery import load_into_registry
from cargo_pack.exceptions import CargoPackConfigError, LifecycleError
from cargo_pack.registry import ComponentRegistry, default_registry


class LifecycleEngine:
    def __init__(self, registry: ComponentRegistry | None = None) -> None:
        self.registry = registry if registry is not None else default_registry

    def clean_target(self, ctx: BuildContext) -> None:

        if ctx.dry_run:
            return
        if ctx.target_dir.exists():
            shutil.rmtree(ctx.target_dir)
        ctx.target_dir.mkdir(parents=True, exist_ok=True)
        ctx.dist_dir.mkdir(parents=True, exist_ok=True)

    def run_phase(self, phase: LifecyclePhase, ctx: BuildContext) -> None:
        for hook in self.registry.before_hooks(phase):
            hook(ctx)

        providers = self.registry.list_providers()
        try:
            match phase:
                case LifecyclePhase.VALIDATE:
                    from cargo_pack.protocols import ValidatorProvider
                    for provider in providers:
                        if isinstance(provider, ValidatorProvider):
                            provider.validate(ctx)
                case LifecyclePhase.RENDER:
                    from cargo_pack.protocols import TemplateRendererProvider
                    for provider in providers:
                        if isinstance(provider, TemplateRendererProvider):
                            provider.render(ctx)
                case LifecyclePhase.BUILD:
                    from cargo_pack.protocols import ImageBuilderProvider
                    for provider in providers:
                        if isinstance(provider, ImageBuilderProvider):
                            provider.build(ctx)
                case LifecyclePhase.PACKAGE:
                    from cargo_pack.protocols import PackagerProvider
                    for provider in providers:
                        if isinstance(provider, PackagerProvider):
                            provider.package(ctx)
                case LifecyclePhase.PUBLISH:
                    from cargo_pack.protocols import PublisherProvider
                    for provider in providers:
                        if isinstance(provider, PublisherProvider):
                            provider.publish(ctx)
        except Exception as exc:
            if isinstance(exc, (CargoPackConfigError, LifecycleError)):
                raise
            raise LifecycleError(
                f"[{ctx.project_name}] Phase '{phase.value}' failed: {exc}"
            ) from exc

        for hook in self.registry.after_hooks(phase):
            hook(ctx)

    def execute_package(
        self,
        package_dir: Path,
        workspace_root: Path,
        phases: list[LifecyclePhase] | None = None,
        cli_vars: dict[str, str] | None = None,
        version_override: str | None = None,
        clean: bool = True,
        dry_run: bool = False,
        workspace_images: dict[str, str] | None = None,
    ) -> BuildContext:
        ctx = build_context(
            package_dir=package_dir,
            workspace_root=workspace_root,
            cli_vars=cli_vars,
            version_override=version_override,
            dry_run=dry_run,
        )
        if workspace_images is not None:
            ctx.artifacts["workspace_images"] = dict(workspace_images)

        # Load any app/package-local hook script without modifying the library
        hook_rel = ctx.config.get("hook_script", "cargo_hooks.py")
        hook_path = ctx.resolve_path(hook_rel)
        if hook_path.is_file():
            load_into_registry(self.registry, extra_hook_files=[hook_path])

        if clean:
            self.clean_target(ctx)
        elif not dry_run:
            ctx.target_dir.mkdir(parents=True, exist_ok=True)
            ctx.dist_dir.mkdir(parents=True, exist_ok=True)

        for phase in parse_phases(phases, ctx.config):
            self.run_phase(phase, ctx)

        return ctx

    def execute_workspace(
        self,
        start_dir: Path,
        package_names: list[str] | None = None,
        all_packages: bool = False,
        phases: list[LifecyclePhase] | None = None,
        cli_vars: dict[str, str] | None = None,
        version_override: str | None = None,
        clean: bool = True,
        dry_run: bool = False,
    ) -> dict[str, BuildContext]:
        ws_root = find_workspace_root(start_dir)
        load_into_registry(self.registry, extra_hook_files=[
                           ws_root / "cargo_hooks.py"])

        discovered = discover_workspace_packages(ws_root)
        if not discovered:
            raise CargoPackConfigError(
                f"No packages/modules found under {ws_root}")

        if package_names:
            for name in package_names:
                if name not in discovered:
                    raise CargoPackConfigError(
                        f"Unknown package '{name}'. Available: {', '.join(discovered)}"
                    )
            selected = order_packages_by_dependency(package_names, discovered)
        elif all_packages:
            selected = order_packages_by_dependency(
                list(discovered.keys()), discovered)
        else:
            cwd_res = start_dir.resolve()
            matched = [k for k, v in discovered.items() if v == cwd_res]
            selected = matched if matched else [next(iter(discovered.keys()))]

        workspace_images: dict[str, str] = {}
        results: dict[str, BuildContext] = {}

        for name in selected:
            ctx = self.execute_package(
                package_dir=discovered[name],
                workspace_root=ws_root,
                phases=phases,
                cli_vars=cli_vars,
                version_override=version_override,
                clean=clean,
                dry_run=dry_run,
                workspace_images=workspace_images,
            )
            img_ref = ctx.artifacts.get(
                "pinned_image_ref") or ctx.artifacts.get("primary_image")
            if img_ref:
                workspace_images[name] = img_ref
            results[name] = ctx

        return results
