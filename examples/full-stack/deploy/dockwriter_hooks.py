"""Hooks for the deploy package: write a release manifest next to the zip.

Files named dockwriter_hooks.py are loaded automatically for their package.
"""

import json

from dockwriter.hooks import after


@after(step="compose.render")
@after(step="compose.pin")
def write_manifest(event):
    ctx = event.ctx
    images = {
        name: ctx.properties.get(f"images.{name}")
        for name in ctx.package.core.depends_on
        if ctx.properties.get(f"images.{name}")
    }
    manifest = {
        "release": ctx.version,
        "profiles": ctx.properties.get("profiles") or "",
        "images": images,
        "postgres": ctx.properties.get("postgres_version"),
    }
    path = ctx.paths.target / "release.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    ctx.log.info("[%s] wrote %s", ctx.name, path)
