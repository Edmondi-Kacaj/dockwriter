from __future__ import annotations

import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from dockwriter.config.schema import SectionModel
from dockwriter.core.artifacts import Bundle, DockerImage, RenderedFiles
from dockwriter.core.errors import LifecycleError
from dockwriter.core.phases import Phase
from dockwriter.providers.base import ConfiguredProvider
from dockwriter.providers.templates.provider import TemplateSet
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class IncludeEntry(SectionModel):
    src: str
    dest: str | None = None


class ZipConfig(SectionModel):
    enabled: bool = False
    filename: str | None = None
    """Defaults to ``<name>-<version>-release.zip`` in dist/."""
    include: list[str | IncludeEntry] = Field(default_factory=list)
    pin_image_ref: bool = False
    """After pushing, re-render templates with the digest ref and rebuild the zip."""


class PackageConfig(SectionModel):
    """``[tool.dockwriter.package]``"""

    zip: ZipConfig = Field(default_factory=ZipConfig)


def _entries(ctx: BuildContext, cfg: ZipConfig) -> list[tuple[Path, str]]:
    entries: list[tuple[Path, str]] = []
    rendered = ctx.artifacts.get(RenderedFiles)
    for p in rendered.files if rendered else []:
        if p.is_file():
            try:
                entries.append((p, p.relative_to(ctx.paths.target).as_posix()))
            except ValueError:
                entries.append((p, p.name))

    for item in cfg.include:
        spec = item if isinstance(item, BaseModel) else IncludeEntry(src=item)
        src = ctx.paths.target / spec.src
        if not src.exists():
            src = ctx.paths.source(spec.src)
        arc_base = spec.dest or Path(spec.src).name
        if src.is_file():
            entries.append((src, Path(arc_base).as_posix()))
        elif src.is_dir():
            for child in sorted(src.rglob("*")):
                if child.is_file():
                    entries.append((child, f"{arc_base}/{child.relative_to(src).as_posix()}"))
    return entries


def write_zip(ctx: BuildContext, cfg: ZipConfig) -> Bundle:
    name = cfg.filename or f"{ctx.name}-{ctx.version}-release.zip"
    bundle = Bundle(path=(ctx.paths.dist / name).resolve())
    if ctx.dry_run:
        return bundle
    ctx.paths.dist.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(bundle.path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            seen: set[str] = set()
            for src, arcname in _entries(ctx, cfg):
                if arcname not in seen:
                    seen.add(arcname)
                    zf.write(src, arcname=arcname)
    except OSError as exc:
        raise LifecycleError(f"[{ctx.name}] Failed writing '{bundle.path}': {exc}") from exc
    return bundle


class ZipStep(Step):
    """Create the release zip from rendered files and ``include`` entries."""

    name = "bundle.zip"
    phase = Phase.PACKAGE
    order = 50
    produces = (Bundle,)
    provider: BundleProvider

    def enabled(self, ctx: BuildContext) -> bool:
        return self.provider.config(ctx).zip.enabled

    def run(self, ctx: BuildContext) -> None:
        ctx.artifacts.put(write_zip(ctx, self.provider.config(ctx).zip))


class PinZipStep(Step):
    """After the push, rebuild the zip with templates (and the compose file)
    pinned to image digests."""

    name = "bundle.pin"
    phase = Phase.PUBLISH
    order = 70
    requires = (Bundle,)
    after = ("registry.push", "compose.pin")
    provider: BundleProvider

    def enabled(self, ctx: BuildContext) -> bool:
        cfg = self.provider.config(ctx).zip
        return cfg.enabled and cfg.pin_image_ref

    def run(self, ctx: BuildContext) -> None:
        if ctx.dry_run:
            return
        image = ctx.artifacts.get(DockerImage)
        templates = TemplateSet(ctx)
        if image is not None and image.digest and templates:
            templates.render(extra={"image.ref": image.digest})
        ctx.artifacts.put(write_zip(ctx, self.provider.config(ctx).zip))


class BundleProvider(ConfiguredProvider[PackageConfig]):
    """Release archives."""

    name = "bundle"
    config_key = "package"
    config_model = PackageConfig

    def steps(self, ctx: BuildContext) -> list[Step]:
        return [ZipStep(self), PinZipStep(self)]
