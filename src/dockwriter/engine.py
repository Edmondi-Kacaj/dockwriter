from __future__ import annotations

import logging
import os
import shutil
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

from dockwriter.core.artifacts import ArtifactStore, DockerImage
from dockwriter.core.context import BuildContext
from dockwriter.core.errors import BuildFailed, ConfigError, DockwriterError, LifecycleError
from dockwriter.core.paths import BuildPaths, ensure_within
from dockwriter.core.phases import Phase
from dockwriter.core.properties import PropertyValue
from dockwriter.hooks.hook import HookEvent
from dockwriter.info.base import InfoBag
from dockwriter.plugins.loader import load_local
from dockwriter.registry import Registry
from dockwriter.reporting import Reporter
from dockwriter.results import PackageResult, RunResult, Status, StepResult
from dockwriter.steps.base import Step
from dockwriter.steps.plan import Plan, Planner
from dockwriter.workspace.package import Package
from dockwriter.workspace.workspace import Workspace

ENV_VAR_PREFIX = "DOCKWRITER_VAR_"
"""Environment variables with this prefix become properties (prefix removed, lower-cased)."""

SKIP_ENV_VAR = "DOCKWRITER_SKIP"
PROFILES_ENV_VAR = "DOCKWRITER_PROFILES"
"""Comma-separated step names or globs to skip, e.g. in CI: ``DOCKWRITER_SKIP=registry.*``."""

log = logging.getLogger("dockwriter")


@dataclass
class RunOptions:
    """What to run. Mirrors the CLI flags."""

    phases: list[str] = field(default_factory=list)
    packages: list[str] = field(default_factory=list)
    all_packages: bool = False
    only: bool = False
    skip: list[str] = field(default_factory=list)
    properties: dict[str, str] = field(default_factory=dict)
    version: str | None = None
    clean: bool = True
    dry_run: bool = False
    keep_going: bool = False
    """When a package fails, still build the packages that don't depend on it,
    then raise ``BuildFailed``. Default: stop at the first failure."""
    profiles: list[str] = field(default_factory=list)
    """Active profiles, in order (later ones win). ``DOCKWRITER_PROFILES`` adds more."""

    def active_profiles(self) -> list[str]:
        from_env = [p.strip() for p in os.environ.get(PROFILES_ENV_VAR, "").split(",")]
        return list(dict.fromkeys([*self.profiles, *(p for p in from_env if p)]))


class Engine:
    """Loads the workspace, plans each package and runs the plan with hooks."""

    def __init__(self, registry: Registry | None = None) -> None:
        """Args:
        registry: Start from this registry. Default: all installed plugins.
        """
        self.registry = registry if registry is not None else Registry.with_plugins()
        self._loaded_roots: set[Path] = set()
        self._expected_images: dict[tuple[Any, ...], dict[str, str]] = {}

    # Context

    def create_context(
        self,
        package: Package,
        workspace: Workspace,
        registry: Registry,
        options: RunOptions,
        upstream: dict[str, ArtifactStore],
        *,
        workspace_images: bool = True,
    ) -> BuildContext:
        """Build a package's context: paths, info objects and layered properties.

        Property layers, lowest to highest priority: info objects (project,
        git, build...), images of packages built earlier (``images.<name>``),
        ``[tool.dockwriter.workspace.properties]`` at the root,
        ``[tool.dockwriter.properties]``, ``DOCKWRITER_VAR_*`` env vars, ``--set``.
        """
        core = package.core
        paths = BuildPaths.create(
            package.root, workspace.root, core.target_dir, core.resolved_dist_dir
        )
        ctx = BuildContext(
            package=package,
            workspace=workspace,
            paths=paths,
            registry=registry,
            upstream=upstream,
            dry_run=options.dry_run,
        )
        ctx.info = InfoBag([p.collect(package) for p in registry.info_providers.values()])
        ctx.properties.add_layer("info", ctx.info.to_properties())

        ctx.properties.add_layer("packages", self._package_properties(workspace, options))
        if workspace_images:
            expected = self.expected_images(workspace, options)
            ctx.properties.add_layer("planned images", _image_properties(expected))
        built: dict[str, str] = {}
        for name, store in upstream.items():
            image = store.get(DockerImage)
            if image is not None:
                built[name] = image.pinned_ref
        ctx.properties.add_layer("upstream", _image_properties(built))
        ctx.properties.add_layer("workspace", workspace.config.properties)
        ctx.properties.add_layer("config", core.properties)
        active = options.active_profiles()
        profile_props: dict[str, Any] = {"profiles": ",".join(active)}
        for name in active:
            for profile in (workspace.config.profiles.get(name), core.profiles.get(name)):
                if profile is not None:
                    profile_props.update(profile.properties)
        ctx.properties.add_layer("profile", profile_props)
        ctx.properties.add_layer(
            "env",
            {
                k[len(ENV_VAR_PREFIX) :].lower(): v
                for k, v in os.environ.items()
                if k.startswith(ENV_VAR_PREFIX) and len(k) > len(ENV_VAR_PREFIX)
            },
        )
        ctx.properties.add_layer("cli", options.properties)
        return ctx

    @staticmethod
    def _package_properties(workspace: Workspace, options: RunOptions) -> dict[str, Any]:
        """``packages.<name>.name`` / ``.version`` / ``.path`` for every package."""
        props: dict[str, Any] = {}
        for pkg in workspace.packages.values():
            for key in dict.fromkeys([pkg.name, pkg.name.replace("-", "_")]):
                props[f"packages.{key}.name"] = pkg.name
                props[f"packages.{key}.version"] = pkg.version
                props[f"packages.{key}.path"] = str(pkg.root)
        return props

    def expected_images(self, workspace: Workspace, options: RunOptions) -> dict[str, str]:
        """The primary tag each image-building package will get in this run
        (``images.<name>`` before it's built). Computed once per run setup."""
        key = (
            id(workspace),
            workspace.root,
            tuple(options.active_profiles()),
            tuple(sorted(options.properties.items())),
            options.version,
        )
        cached = self._expected_images.get(key)
        if cached is not None:
            return cached
        from dockwriter.providers.docker.builder import DockerConfig, DockerProvider

        refs: dict[str, str] = {}
        for pkg in workspace.packages.values():
            if not pkg.section("docker", DockerConfig).enabled:
                continue
            try:
                other = self.create_context(
                    pkg, workspace, self.registry, options, {}, workspace_images=False
                )
                refs[pkg.name] = DockerProvider().compute_tags(other)[0]
            except DockwriterError:
                continue  # that package's own plan reports its config error
        self._expected_images[key] = refs
        return refs

    def package_registry(self, package: Package, workspace: Workspace) -> Registry:
        """A copy of the registry plus the package's own plugins and hook files.

        The root package's are already in ``self.registry`` (see ``load_workspace``).
        """
        registry = self.registry.copy()
        if package.root != workspace.root:
            load_local(registry, package.root, package.core.plugins, root=workspace.root)
            load_local(
                registry, package.root, package.core.hooks, root=workspace.root, optional=True
            )
        return registry

    def properties(
        self, start_dir: Path, package: str | None, options: RunOptions
    ) -> dict[str, PropertyValue]:
        """A package's properties before running, with sources."""
        workspace = self.load_workspace(start_dir, options)
        pkg = workspace.select([package] if package else None, cwd=start_dir)[-1]
        registry = self.package_registry(pkg, workspace)
        ctx = self.create_context(pkg, workspace, registry, options, {})
        props = ctx.properties
        return {key: value for key in sorted(props) if (value := props.explain(key))}

    # Planning

    def plan_package(
        self,
        package: Package,
        workspace: Workspace,
        options: RunOptions,
        upstream: dict[str, ArtifactStore] | None = None,
    ) -> tuple[BuildContext, Plan]:
        registry = self.package_registry(package, workspace)
        ctx = self.create_context(package, workspace, registry, options, upstream or {})
        phases = Phase.select(options.phases or package.core.default_phases, only=options.only)
        skip = self.skip_patterns(workspace, options)
        for name in options.active_profiles():
            for profile in (workspace.config.profiles.get(name), package.core.profiles.get(name)):
                if profile is not None:
                    skip.extend(profile.skip)
        plan = Planner(registry.steps(ctx)).plan(ctx, phases, skip=skip)
        return ctx, plan

    @staticmethod
    def skip_patterns(workspace: Workspace, options: RunOptions) -> list[str]:
        """Skips for every package: ``--skip``, ``DOCKWRITER_SKIP`` and
        ``[tool.dockwriter.workspace] skip``. (A package's own ``skip`` is added
        by the planner.)"""
        from_env = [s.strip() for s in os.environ.get(SKIP_ENV_VAR, "").split(",") if s.strip()]
        return [*options.skip, *from_env, *workspace.config.skip]

    def load_workspace(self, start_dir: Path, options: RunOptions) -> Workspace:
        """Load the workspace and register the root's plugins and hook files, which
        apply to every package (once per engine and workspace)."""
        workspace = Workspace.load(start_dir, version_override=options.version)
        self.check_profiles(workspace, options)
        if workspace.root not in self._loaded_roots:
            root = workspace.root
            specs = [*workspace.config.plugins, *workspace.root_config.plugins]
            load_local(self.registry, root, specs, root=root)
            load_local(self.registry, root, workspace.root_config.hooks, root=root, optional=True)
            self._loaded_roots.add(root)
        return workspace

    @staticmethod
    def check_profiles(workspace: Workspace, options: RunOptions) -> None:
        """Raises:
        ConfigError: An active profile that no package or workspace defines.
        """
        defined = set(workspace.config.profiles)
        for package in workspace.packages.values():
            defined |= set(package.core.profiles)
        unknown = [p for p in options.active_profiles() if p not in defined]
        if unknown:
            known = ", ".join(sorted(defined)) or "none defined"
            raise ConfigError(f"Unknown profile(s): {', '.join(unknown)}. Profiles: {known}")

    def plan(self, start_dir: Path, options: RunOptions) -> list[Plan]:
        """Plans for the selected packages, without running anything."""
        workspace = self.load_workspace(start_dir, options)
        selected = workspace.select(
            options.packages, all_packages=options.all_packages, cwd=start_dir
        )
        return [self.plan_package(p, workspace, options)[1] for p in selected]

    # Running

    def run(
        self,
        start_dir: Path,
        options: RunOptions | None = None,
        reporter: Reporter | None = None,
    ) -> RunResult:
        """Plan and run the selected packages in dependency order.

        Raises:
            DockwriterError: The first failure (``ConfigError``, ``PlanError`` or
                ``LifecycleError``), with ``error.result`` set to what ran.
            BuildFailed: With ``keep_going``, after the run, if any package failed.
        """
        options = options or RunOptions()
        reporter = reporter or Reporter()
        workspace = self.load_workspace(start_dir, options)
        selected = workspace.select(
            options.packages, all_packages=options.all_packages, cwd=start_dir
        )

        result = RunResult(dry_run=options.dry_run)
        started = time.monotonic()
        reporter.run_started(selected)
        upstream: dict[str, ArtifactStore] = {}
        failed: set[str] = set()
        try:
            for package in selected:
                record = PackageResult(package.name, package.version)
                result.packages[package.name] = record
                blocked = [d for d in package.core.depends_on if d in failed]
                if blocked:
                    record.status = Status.SKIPPED
                    record.reason = f"depends on {', '.join(blocked)}, which failed"
                    failed.add(package.name)
                    reporter.package_finished(record)
                    continue
                try:
                    self._run_package(package, workspace, options, upstream, record, reporter)
                except DockwriterError as exc:
                    failed.add(package.name)
                    if not options.keep_going:
                        exc.result = result
                        raise
            if failed:
                raise BuildFailed(result)
        finally:
            result.duration = time.monotonic() - started
            reporter.run_finished(result)
        return result

    def _run_package(
        self,
        package: Package,
        workspace: Workspace,
        options: RunOptions,
        upstream: dict[str, ArtifactStore],
        record: PackageResult,
        reporter: Reporter,
    ) -> None:
        started = time.monotonic()
        try:
            ctx, plan = self.plan_package(package, workspace, options, upstream)
            record.context, record.plan = ctx, plan
            record.steps = [
                StepResult(step.name, phase)
                for phase in plan.phases
                for step in plan.steps_to_run(phase)
            ]
            reporter.package_started(ctx, plan)
            self._prepare_dirs(ctx, clean=options.clean)
            self.run_plan(ctx, plan, record=record, reporter=reporter)
            upstream[package.name] = ctx.artifacts
            record.status = Status.OK
        except DockwriterError as exc:
            record.status = Status.FAILED
            record.error = str(exc)
            raise
        finally:
            record.duration = time.monotonic() - started
            reporter.package_finished(record)

    def run_plan(
        self,
        ctx: BuildContext,
        plan: Plan,
        *,
        record: PackageResult | None = None,
        reporter: Reporter | None = None,
    ) -> None:
        """Run a plan: each phase wrapped by phase hooks, each step by step hooks."""
        hooks = ctx.registry.hooks
        reporter = reporter or Reporter()
        results = {s.name: s for s in record.steps} if record else {}
        for phase in plan.phases:
            steps = plan.steps_to_run(phase)
            hooks.run(
                HookEvent(ctx, phase),
                partial(self._run_steps, ctx, phase, steps, results, reporter),
            )

    def _run_steps(
        self,
        ctx: BuildContext,
        phase: Phase,
        steps: Iterable[Step],
        results: dict[str, StepResult],
        reporter: Reporter,
    ) -> None:
        for step in steps:
            log.debug("[%s] %s", ctx.name, step.name)
            step_result = results.get(step.name) or StepResult(step.name, phase)
            reporter.step_started(ctx, step)
            started = time.monotonic()
            try:
                ctx.registry.hooks.run(
                    HookEvent(ctx, phase, step), partial(self._run_step, ctx, step)
                )
            except Exception as exc:
                step_result.status = Status.FAILED
                step_result.error = str(exc)
                raise
            else:
                step_result.status = Status.OK
            finally:
                step_result.duration = time.monotonic() - started
                reporter.step_finished(ctx, step, step_result)

    @staticmethod
    def _run_step(ctx: BuildContext, step: Step) -> None:
        try:
            step.run(ctx)
        except DockwriterError:
            raise
        except Exception as exc:
            raise LifecycleError(f"[{ctx.name}] Step '{step.name}' failed: {exc}") from exc

    @staticmethod
    def _prepare_dirs(ctx: BuildContext, *, clean: bool) -> None:
        if ctx.dry_run:
            return
        target = ensure_within(ctx.paths.target, ctx.paths.root, what="target_dir")
        if clean and target.exists():
            shutil.rmtree(target)
        target.mkdir(parents=True, exist_ok=True)


def _image_properties(refs: dict[str, str]) -> dict[str, str]:
    """``images.<name>`` (and ``images.<name_with_underscores>``) for each ref."""
    props: dict[str, str] = {}
    for name, ref in refs.items():
        props[f"images.{name}"] = ref
        props[f"images.{name.replace('-', '_')}"] = ref
    return props
