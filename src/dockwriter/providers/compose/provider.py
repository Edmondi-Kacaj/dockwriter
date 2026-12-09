"""``[tool.dockwriter.compose]``: write a Docker Compose file that runs the
images this build made.

dockwriter only writes the file; you run it with ``docker compose``.

```toml
[tool.dockwriter.compose]
enabled = true
source = "compose.yaml.j2"   # optional: your compose file (.j2 is rendered with Jinja)
packages = ["api", "worker"] # services that run a package's image (default: auto)

[tool.dockwriter.compose.services.api]
ports = ["8000:8000"]
```
"""

from __future__ import annotations

import functools
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pydantic import Field

from dockwriter.config.schema import SectionModel
from dockwriter.core.artifacts import ComposeFile, DockerImage, RenderedFiles
from dockwriter.core.errors import ConfigError
from dockwriter.core.phases import Phase
from dockwriter.core.process import run_command
from dockwriter.providers.base import ConfiguredProvider
from dockwriter.providers.compose.document import ComposeDocument
from dockwriter.providers.docker.builder import DockerConfig, DockerProvider
from dockwriter.steps.base import Step
from dockwriter.templating.base import display_path

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext
    from dockwriter.templating.base import TemplateEngine

AUTO: Literal["auto"] = "auto"


class ComposeConfig(SectionModel):
    """``[tool.dockwriter.compose]``"""

    enabled: bool = False
    file: str = "compose.yaml"
    """Where to write it, relative to target/."""
    source: str | None = None
    """Your compose file, relative to the package. Rendered first if it has a
    template suffix (``.j2``). Without it, dockwriter writes the file from scratch."""
    name: str | None = None
    """Compose project name. Default: the source's ``name``, else the package name."""
    packages: list[str] | dict[str, str] | None = None
    """Services that run a package's image: a list of packages (service name =
    package name) or ``{service = "package"}``. Default: this package if it builds
    an image, plus the ``depends_on`` packages that build one."""
    services: dict[str, dict[str, Any]] = Field(default_factory=dict)
    """Extra settings per service, merged into the file (or new services, e.g. a database)."""
    volumes: dict[str, Any] = Field(default_factory=dict)
    networks: dict[str, Any] = Field(default_factory=dict)
    pin: bool = True
    """Use registry digests (``repo@sha256:...``) for images pushed in this run."""
    check: bool | Literal["auto"] = AUTO
    """Check the file with ``docker compose config``. auto: when docker compose is installed."""


class ComposeCli:
    """The ``docker compose`` command line."""

    @staticmethod
    @functools.cache
    def available(docker: str = "docker") -> bool:
        """Whether ``docker compose`` works here (checked once per process)."""
        try:
            result = subprocess.run(
                [docker, "compose", "version"], capture_output=True, check=False, timeout=20
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0

    @staticmethod
    def config_command(path: Path, docker: str = "docker") -> list[str]:
        # --no-interpolate: check the structure without needing ${VAR} values set.
        return [docker, "compose", "--file", str(path), "config", "--no-interpolate", "--quiet"]


class ComposeProvider(ConfiguredProvider[ComposeConfig]):
    """Writes the package's compose file."""

    name = "compose"
    config_key = "compose"
    config_model = ComposeConfig

    def steps(self, ctx: BuildContext) -> list[Step]:
        return [RenderComposeStep(self), CheckComposeStep(self), PinComposeStep(self)]

    def output(self, ctx: BuildContext) -> Path:
        return ctx.paths.in_target(self.config(ctx).file)

    # Which services run which package

    def service_packages(self, ctx: BuildContext) -> dict[str, str]:
        """Service name -> package name, from config (or the default)."""
        cfg = self.config(ctx)
        if isinstance(cfg.packages, dict):
            return dict(cfg.packages)
        if isinstance(cfg.packages, list):
            return {p: p for p in cfg.packages}
        names = [ctx.name, *ctx.package.core.depends_on]
        return {n: n for n in names if n in ctx.workspace.packages and _builds_image(ctx, n)}

    def package_services(self, ctx: BuildContext, doc: ComposeDocument) -> dict[str, str]:
        """Service name -> package name: config (or the default) plus the file's markers."""
        auto = self.config(ctx).packages is None
        return doc.package_services(self.service_packages(ctx), auto=auto)

    def check_packages(self, ctx: BuildContext, services: dict[str, str]) -> None:
        """Raises:
        ConfigError: Unknown package, no image, or not built before this one.
        """
        packages = ctx.workspace.packages
        for service, name in services.items():
            if name not in packages:
                raise ConfigError(
                    f"[{ctx.name}] compose service '{service}' runs package '{name}', "
                    f"which doesn't exist. Packages: {', '.join(sorted(packages))}"
                )
            if not _builds_image(ctx, name):
                raise ConfigError(
                    f"[{ctx.name}] compose service '{service}' runs package '{name}', "
                    f"but it doesn't build an image ([tool.dockwriter.docker] enabled = false)"
                )
            if name != ctx.name and name not in ctx.package.core.depends_on:
                raise ConfigError(
                    f"[{ctx.name}] compose service '{service}' runs package '{name}': add "
                    f"'{name}' to depends_on, so its image is built (and pushed) first"
                )

    # Image refs

    def image_ref(self, ctx: BuildContext, package: str, *, pinned: bool) -> str:
        """The image a package's service runs.

        From this run if the package was built (its digest once pushed, with
        ``pinned``), otherwise the tag its config gives it (``images.<name>``).
        """
        store = ctx.artifacts if package == ctx.name else ctx.upstream.get(package)
        image = store.get(DockerImage) if store is not None else None
        if image is not None:
            return image.pinned_ref if pinned else image.ref
        if package == ctx.name:
            return DockerProvider().compute_tags(ctx)[0]
        return str(ctx.properties[f"images.{package}"])

    # The document

    def source(self, ctx: BuildContext) -> tuple[Path, TemplateEngine | None] | None:
        cfg = self.config(ctx)
        if not cfg.source:
            return None
        path = ctx.paths.source(ctx.render(cfg.source))
        engines = ctx.registry.template_engines.values()
        engine = next((e for e in engines if any(path.name.endswith(s) for s in e.suffixes)), None)
        return path, engine

    def load_source(self, ctx: BuildContext, *, at_plan_time: bool = False) -> ComposeDocument:
        found = self.source(ctx)
        if found is None:
            return ComposeDocument()
        path, engine = found
        shown = display_path(path, ctx)
        if not path.is_file():
            raise ConfigError(f"[{ctx.name}] compose source {shown} doesn't exist")
        text = path.read_text(encoding="utf-8")
        if engine is not None:
            if at_plan_time:
                engine.check(text, ctx, source=path)
                return ComposeDocument()
            text = engine.render(text, ctx, source=path)
        return ComposeDocument.parse(text, source=shown)

    def document(
        self, ctx: BuildContext, *, pinned: bool
    ) -> tuple[ComposeDocument, dict[str, str]]:
        """The compose file to write, and the image of each package service."""
        cfg = self.config(ctx)
        doc = self.load_source(ctx)
        services = self.package_services(ctx, doc)
        self.check_packages(ctx, services)

        doc.data["name"] = cfg.name or doc.data.get("name") or ctx.name
        doc.data.setdefault("services", {})
        images: dict[str, str] = {}
        for service, package in services.items():
            images[service] = self.image_ref(ctx, package, pinned=pinned)
            doc.set_image(service, images[service])
        for service, package in services.items():
            deps = ctx.workspace.packages[package].core.depends_on
            doc.add_depends_on(service, [s for s, p in services.items() if p in deps])

        extra: dict[str, Any] = {"services": cfg.services}
        if cfg.volumes:
            extra["volumes"] = cfg.volumes
        if cfg.networks:
            extra["networks"] = cfg.networks
        doc.merge(_render(ctx, extra))
        doc.data = _ordered(doc.data)
        return doc, images


def _builds_image(ctx: BuildContext, package: str) -> bool:
    return ctx.workspace.packages[package].section("docker", DockerConfig).enabled


def _render(ctx: BuildContext, value: Any) -> Any:
    """``${...}`` in config values. Unknown names (compose's own ``${VAR}``) are kept."""
    if isinstance(value, str):
        return ctx.properties.render(value)
    if isinstance(value, dict):
        return {k: _render(ctx, v) for k, v in value.items()}
    if isinstance(value, list):
        return [_render(ctx, v) for v in value]
    return value


def _ordered(data: dict[str, Any]) -> dict[str, Any]:
    first = ("name", "services")
    return {**{k: data[k] for k in first if k in data}, **data}


class RenderComposeStep(Step):
    """Write the compose file into target/ with the images of this build."""

    name = "compose.render"
    phase = Phase.RENDER
    order = 30
    after = ("templates.render",)
    produces = (ComposeFile,)
    provider: ComposeProvider

    def enabled(self, ctx: BuildContext) -> bool:
        return self.provider.config(ctx).enabled

    def check(self, ctx: BuildContext) -> None:
        cfg = self.provider.config(ctx)
        doc = self.provider.load_source(ctx, at_plan_time=True)
        services = self.provider.package_services(ctx, doc)
        self.provider.check_packages(ctx, services)
        if not (services or cfg.services or cfg.source):
            raise ConfigError(
                f"[{ctx.name}] [tool.dockwriter.compose] has nothing to write: set "
                "source, packages or services (or enable docker for this package)"
            )
        if cfg.check is True and not ComposeCli.available():
            raise ConfigError(
                f"[{ctx.name}] [tool.dockwriter.compose] check = true, but 'docker compose' "
                'isn\'t available. Install it, or set check = "auto" or false.'
            )

    def run(self, ctx: BuildContext) -> None:
        cfg = self.provider.config(ctx)
        doc, images = self.provider.document(ctx, pinned=cfg.pin)
        out = self.provider.output(ctx)
        compose = ComposeFile(path=out, images=images, pinned=cfg.pin and _all_pinned(images))
        ctx.artifacts.put(compose)
        ctx.properties.set("compose.file", str(out), source="compose")
        if ctx.dry_run:
            return
        doc.write(out)
        files = ctx.artifacts.get(RenderedFiles) or RenderedFiles()
        if out not in files.files:
            files.files.append(out)
        ctx.artifacts.put(files)


def _all_pinned(images: dict[str, str]) -> bool:
    return bool(images) and all("@sha256:" in ref for ref in images.values())


class CheckComposeStep(Step):
    """``docker compose config``: catches mistakes before anyone runs the file."""

    name = "compose.check"
    phase = Phase.RENDER
    order = 40
    requires = (ComposeFile,)
    provider: ComposeProvider

    def enabled(self, ctx: BuildContext) -> bool:
        cfg = self.provider.config(ctx)
        if not cfg.enabled or cfg.check is False:
            return False
        return cfg.check is True or ComposeCli.available()

    def run(self, ctx: BuildContext) -> None:
        compose = ctx.artifacts.require(ComposeFile)
        argv = ComposeCli.config_command(compose.path)
        run_command(ctx, argv, what=self.name, cwd=compose.path.parent)


class PinComposeStep(Step):
    """After the push, write the file again with image digests."""

    name = "compose.pin"
    phase = Phase.PUBLISH
    order = 60
    after = ("registry.push",)
    requires = (ComposeFile,)
    provider: ComposeProvider

    def enabled(self, ctx: BuildContext) -> bool:
        cfg = self.provider.config(ctx)
        return cfg.enabled and cfg.pin

    def run(self, ctx: BuildContext) -> None:
        current = ctx.artifacts.require(ComposeFile)
        doc, images = self.provider.document(ctx, pinned=True)
        if images == current.images:
            return
        ctx.artifacts.put(ComposeFile(path=current.path, images=images, pinned=_all_pinned(images)))
        if not ctx.dry_run:
            doc.write(current.path)
