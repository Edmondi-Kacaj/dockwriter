from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import Field

from dockwriter.config.schema import SectionModel
from dockwriter.core.artifacts import DockerImage
from dockwriter.core.errors import ConfigError
from dockwriter.core.phases import Phase
from dockwriter.providers.base import ConfiguredProvider
from dockwriter.providers.docker.builders import BuildRequest, ImageBuilder
from dockwriter.providers.docker.registry import RegistryConfig
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext

AUTO = "auto"
AUTO_ORDER = ("bake", "cli", "docker")
BUILDER_ENV_VAR = "DOCKWRITER_BUILDER"
"""Overrides ``builder`` for one run, e.g. ``DOCKWRITER_BUILDER=cli dockwriter build``."""
"""``builder = "auto"`` picks the first available of these."""


class DockerConfig(SectionModel):
    """``[tool.dockwriter.docker]``"""

    enabled: bool = False
    builder: str = AUTO
    """``auto`` (bake when docker buildx works, else cli, else docker), ``bake``,
    ``cli`` (plain docker build), ``docker`` (Docker API), or a plugin's builder.
    ``DOCKWRITER_BUILDER`` overrides it for one run."""
    image_name: str | None = None
    """Defaults to ``registry.repository``, then the package name."""
    tags: list[str] = Field(default_factory=lambda: ["${project.version}"])
    dockerfile: str | None = None
    """Defaults to a Dockerfile rendered into target/, then ``Dockerfile`` in the package."""
    context: str = "."
    target: str | None = None
    """Multi-stage build target."""
    build_args: dict[str, str | int | float | bool] = Field(default_factory=dict)
    labels: dict[str, str] = Field(default_factory=dict)
    oci_labels: bool = True
    """Add ``org.opencontainers.image.*`` labels (title, version, revision, created)."""
    platform: str | None = None
    """One platform. Prefer ``platforms``."""
    platforms: list[str] = Field(default_factory=list)
    """E.g. ``["linux/amd64", "linux/arm64"]``. More than one needs the bake builder."""
    cache_from: list[str] = Field(default_factory=list)
    """BuildKit cache sources, e.g. ``["type=gha"]`` or ``["type=registry,ref=..."]``."""
    cache_to: list[str] = Field(default_factory=list)
    """BuildKit cache exports, e.g. ``["type=gha,mode=max"]``."""
    secrets: list[str] = Field(default_factory=list)
    """Build secrets, e.g. ``["id=npm,env=NPM_TOKEN"]`` (``RUN --mount=type=secret``)."""
    ssh: list[str] = Field(default_factory=list)
    """SSH agent sockets or keys, e.g. ``["default"]``."""
    pull: bool = False
    """Always pull newer base images."""
    no_cache: bool = False


class ComputeTagsStep(Step):
    """Work out image tags early, so render-phase templates can use ``${image.ref}``.
    Also checks, at plan time, that the chosen builder supports the config."""

    name = "docker.tags"
    phase = Phase.VALIDATE
    order = 40
    provider: DockerProvider

    def enabled(self, ctx: BuildContext) -> bool:
        return self.provider.config(ctx).enabled

    def check(self, ctx: BuildContext) -> None:
        request = self.provider.build_request(ctx, at_plan_time=True)
        self.provider.builder(ctx).check(ctx, request)

    def run(self, ctx: BuildContext) -> None:
        tags = self.provider.compute_tags(ctx)
        ctx.properties.set("image.ref", tags[0], source="docker")
        ctx.properties.set("image.tags", ",".join(tags), source="docker")


class BuildImageStep(Step):
    """Build the Docker image with the configured builder."""

    name = "docker.build"
    phase = Phase.BUILD
    order = 40
    produces = (DockerImage,)
    provider: DockerProvider

    def enabled(self, ctx: BuildContext) -> bool:
        return self.provider.config(ctx).enabled

    def run(self, ctx: BuildContext) -> None:
        builder = self.provider.builder(ctx)
        request = self.provider.build_request(ctx)
        image = DockerImage(
            tags=list(request.tags), builder=builder.name, platforms=list(request.platforms)
        )
        ctx.artifacts.put(image)
        ctx.properties.set("image.ref", image.ref, source="docker")
        ctx.log.info("[%s] building %s with %s", ctx.name, image.ref, builder.name)
        if ctx.dry_run:
            return
        builder.build(ctx, request, image)


class DockerProvider(ConfiguredProvider[DockerConfig]):
    """Builds the package's Docker image."""

    name = "docker"
    config_key = "docker"
    config_model = DockerConfig

    def steps(self, ctx: BuildContext) -> list[Step]:
        return [ComputeTagsStep(self), BuildImageStep(self)]

    def builder(self, ctx: BuildContext, name: str | None = None) -> ImageBuilder:
        """The image builder for this package.

        Raises:
            ConfigError: For an unknown builder, or ``auto`` with none available.
        """
        builders = ctx.registry.image_builders
        wanted = name or os.environ.get(BUILDER_ENV_VAR) or self.config(ctx).builder
        if wanted == AUTO:
            for candidate in AUTO_ORDER:
                if candidate in builders and builders[candidate].available():
                    return builders[candidate]
            raise ConfigError(f"[{ctx.name}] No image builder is available")
        if wanted not in builders:
            raise ConfigError(
                f"[{ctx.name}] Unknown docker builder '{wanted}'. "
                f"Available: {AUTO}, {', '.join(sorted(builders))}"
            )
        return builders[wanted]

    def compute_tags(self, ctx: BuildContext) -> list[str]:
        """Full refs (``registry/repo:tag``) for every configured tag."""
        cfg = self.config(ctx)
        reg = ctx.section("registry", RegistryConfig)
        repo = ctx.render(cfg.image_name or reg.repository or ctx.name)
        url = ctx.render(reg.url or "").strip().strip("/")
        base = f"{url}/{repo}" if url else repo
        extra = {"version": ctx.version, "name": ctx.name}
        return [f"{base}:{ctx.properties.render(t, extra=extra)}" for t in cfg.tags]

    def labels(self, ctx: BuildContext) -> dict[str, str]:
        cfg = self.config(ctx)
        labels: dict[str, str] = {}
        if cfg.oci_labels:
            props = ctx.properties
            labels["org.opencontainers.image.title"] = ctx.name
            labels["org.opencontainers.image.version"] = ctx.version
            if props.get("git.commit"):
                labels["org.opencontainers.image.revision"] = str(props["git.commit"])
            if props.get("build.timestamp"):
                labels["org.opencontainers.image.created"] = str(props["build.timestamp"])
        labels.update({k: ctx.render(v) for k, v in cfg.labels.items()})
        return labels

    def build_request(self, ctx: BuildContext, *, at_plan_time: bool = False) -> BuildRequest:
        """Turn config into a ``BuildRequest`` (paths resolved, ``${...}`` rendered)."""
        cfg = self.config(ctx)
        platforms = list(cfg.platforms) or ([cfg.platform] if cfg.platform else [])
        return BuildRequest(
            name=ctx.name,
            context=ctx.paths.source(ctx.render(cfg.context)),
            dockerfile=self.find_dockerfile(ctx, at_plan_time=at_plan_time),
            tags=self.compute_tags(ctx),
            args={k: ctx.render(str(v)) for k, v in cfg.build_args.items()},
            labels=self.labels(ctx),
            platforms=platforms,
            target=cfg.target,
            cache_from=[ctx.render(c) for c in cfg.cache_from],
            cache_to=[ctx.render(c) for c in cfg.cache_to],
            secrets=list(cfg.secrets),
            ssh=list(cfg.ssh),
            pull=cfg.pull,
            no_cache=cfg.no_cache,
        )

    def find_dockerfile(self, ctx: BuildContext, *, at_plan_time: bool = False) -> Path:
        """Locate the Dockerfile.

        At plan time a Dockerfile that a template will render is accepted even
        though it doesn't exist yet.

        Raises:
            ConfigError: If there is no Dockerfile.
        """
        cfg = self.config(ctx)
        from dockwriter.providers.templates.provider import TemplateSet

        candidates = (
            [ctx.paths.source(cfg.dockerfile)]
            if cfg.dockerfile
            else [ctx.paths.target / "Dockerfile", ctx.paths.root / "Dockerfile"]
        )
        for path in candidates:
            if path.is_file():
                return path
        if at_plan_time and any(job.dest.name == "Dockerfile" for job in TemplateSet(ctx).jobs()):
            return candidates[0]
        tried = ", ".join(str(p) for p in candidates)
        raise ConfigError(f"[{ctx.name}] No Dockerfile found (looked at: {tried})")
