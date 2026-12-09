"""A local dockwriter plugin: everything here is plain Python objects.

Loaded with `plugins = ["plugins/acme.py"]`. To share it between
repositories, put it in a package and register it with an entry point:

    [project.entry-points."dockwriter.plugins"]
    acme = "acme_dockwriter:AcmePlugin"
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from pathlib import Path
from typing import Any, ClassVar

from dockwriter import Phase, Plugin, RenderedFiles, Step
from dockwriter.config.schema import SectionModel
from dockwriter.hooks import after
from dockwriter.operations import Operation
from dockwriter.providers.base import ConfiguredProvider

# -- A step with its own config section ---------------------------------------


class VersionFileConfig(SectionModel):
    """[tool.dockwriter.version_file]: unknown keys are errors, like built-ins."""

    enabled: bool = False
    path: str = "version.json"


class VersionFileStep(Step):
    """Write target/<path> with the version and git commit, for the app to serve."""

    name = "acme.version-file"
    phase = Phase.RENDER
    order = 25  # after templates.render (20)
    produces = (RenderedFiles,)

    def enabled(self, ctx):
        return self.provider.config(ctx).enabled

    def run(self, ctx):
        out = ctx.paths.in_target(self.provider.config(ctx).path)
        data = {
            "name": ctx.name,
            "version": ctx.version,
            "commit": ctx.properties.get("git.commit"),
            "built_at": ctx.properties.get("build.timestamp"),
        }
        if not ctx.dry_run:
            out.write_text(json.dumps(data, indent=2) + "\n")
        files = ctx.artifacts.get(RenderedFiles) or RenderedFiles()
        files.files.append(out)
        ctx.artifacts.put(files)


class ChecksumsStep(Step):
    """Write SHA256SUMS for everything in target/dist (wheels, the zip)."""

    name = "acme.checksums"
    phase = Phase.PACKAGE
    order = 90
    after = ("bundle.zip", "python.build")

    def run(self, ctx):
        dist = ctx.paths.dist
        if ctx.dry_run or not dist.is_dir():
            return
        lines = [
            f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}"
            for f in sorted(dist.iterdir())
            if f.is_file() and f.name != "SHA256SUMS"
        ]
        (dist / "SHA256SUMS").write_text("\n".join(lines) + "\n")


class AcmeProvider(ConfiguredProvider[VersionFileConfig]):
    name = "acme"
    config_key = "version_file"
    config_model = VersionFileConfig

    def steps(self, ctx):
        return [VersionFileStep(self), ChecksumsStep(self)]


# -- A file operation: [[tool.dockwriter.ops]] type = "write" ----------------


class WriteOperation(Operation):
    """{ type = "write", dest = "FILE", content = "..." } writes text into target/."""

    op_type = "write"

    def execute(self, ctx) -> list[Path]:
        dest = ctx.paths.in_target(self.get(ctx, "dest"))
        if not ctx.dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(ctx.render(self.get(ctx, "content")) + "\n")
        return [dest]


# -- A Jinja filter -------------------------------------------------------------


def slug(value: str) -> str:
    """'greeter-service 0.5.0' -> 'greeter-service-0-5-0'."""
    return re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")


# -- A hook ---------------------------------------------------------------------


@after("publish")
def notify(event):
    """Tell a chat webhook about the release, if NOTIFY_URL is set."""
    import os

    url = os.environ.get("NOTIFY_URL")
    text = f"{event.ctx.name} {event.ctx.version} published"
    if not url:
        event.ctx.log.info("[%s] %s (set NOTIFY_URL to post it)", event.ctx.name, text)
        return
    body = json.dumps({"text": text}).encode()
    request = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    urllib.request.urlopen(request, timeout=10)


# -- The plugin: what it adds ---------------------------------------------------


class AcmePlugin(Plugin):
    name = "acme"
    description = "Version file, checksums, a write operation, a slug filter, notifications"
    providers = (AcmeProvider,)
    operations: ClassVar[dict[str, type[Operation]]] = {"write": WriteOperation}
    template_filters: ClassVar[dict[str, Any]] = {"slug": slug}
    hooks = (notify,)
