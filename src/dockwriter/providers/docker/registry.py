from __future__ import annotations

from typing import TYPE_CHECKING

from dockwriter.config.schema import SectionModel
from dockwriter.core.artifacts import DockerImage
from dockwriter.core.errors import LifecycleError
from dockwriter.core.phases import Phase
from dockwriter.providers.base import ConfiguredProvider
from dockwriter.providers.docker.builders import env_auth
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class RegistryConfig(SectionModel):
    """``[tool.dockwriter.registry]``. Credentials come only from environment variables."""

    enabled: bool = False
    url: str | None = None
    repository: str | None = None
    username_env: str = "DOCKWRITER_REGISTRY_USERNAME"
    password_env: str = "DOCKWRITER_REGISTRY_PASSWORD"


class PushImageStep(Step):
    """Push every image tag (with the builder that built it) and record the digest."""

    name = "registry.push"
    phase = Phase.PUBLISH
    order = 60
    requires = (DockerImage,)
    provider: RegistryProvider

    def enabled(self, ctx: BuildContext) -> bool:
        return self.provider.config(ctx).enabled

    def run(self, ctx: BuildContext) -> None:
        from dockwriter.providers.docker.builder import DockerProvider

        image = ctx.artifacts.require(DockerImage)
        if ctx.dry_run:
            return
        docker = ctx.registry.providers.get("docker")
        if not isinstance(docker, DockerProvider):
            raise LifecycleError(f"[{ctx.name}] registry.push needs the docker provider")
        cfg = self.provider.config(ctx)
        builder = docker.builder(ctx, image.builder)
        request = docker.build_request(ctx)
        digest = builder.push(ctx, request, image, env_auth(cfg.username_env, cfg.password_env))

        image.digest = digest
        ctx.properties.set("image.pinned_ref", image.pinned_ref, source="registry")
        if digest:
            ctx.properties.set("image.digest", digest, source="registry")


class RegistryProvider(ConfiguredProvider[RegistryConfig]):
    """Pushes images to a container registry."""

    name = "registry"
    config_key = "registry"
    config_model = RegistryConfig

    def steps(self, ctx: BuildContext) -> list[Step]:
        return [PushImageStep(self)]
