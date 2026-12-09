from __future__ import annotations

import argparse
from typing import TYPE_CHECKING, Any

from dockwriter.cli.command import Command
from dockwriter.cli.commands.options import add_json_arg
from dockwriter.workspace.workspace import Workspace

if TYPE_CHECKING:
    from dockwriter.cli.app import App


class PackagesCommand(Command):
    name = "packages"
    help = "List the workspace's packages in build order"

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--version", dest="version_override", help=argparse.SUPPRESS)
        add_json_arg(parser)

    def run(self, args: argparse.Namespace, app: App) -> int:
        ws = Workspace.load(app.directory, version_override=args.version_override)
        packages = ws.select(all_packages=True)
        current = ws.package_for_dir(app.directory)
        rows: list[dict[str, Any]] = [
            {
                "name": p.name,
                "version": p.version,
                "path": p.root.relative_to(ws.root).as_posix() if p.root != ws.root else ".",
                "depends_on": p.core.depends_on,
                "current": current is not None and current.name == p.name,
            }
            for p in packages
        ]
        if args.json:
            app.console.json({"root": str(ws.root), "packages": rows})
            return 0
        c = app.console
        c.out(c.style(f"Workspace {ws.root}", "bold"))
        width = max(len(r["name"]) for r in rows)
        for r in rows:
            mark = "*" if r["current"] else " "
            deps = f"  depends on {', '.join(r['depends_on'])}" if r["depends_on"] else ""
            c.out(
                f"{mark} {r['name']:<{width}}  {r['version']:<10} {r['path']}{c.style(deps, 'dim')}"
            )
        return 0
