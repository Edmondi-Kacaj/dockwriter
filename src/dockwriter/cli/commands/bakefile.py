from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TYPE_CHECKING

from dockwriter.cli.command import Command
from dockwriter.cli.commands.options import add_package_args, add_property_args, run_options
from dockwriter.core.errors import ConfigError
from dockwriter.providers.docker.bake import BakeFile
from dockwriter.providers.docker.builder import DockerProvider

if TYPE_CHECKING:
    from dockwriter.cli.app import App


class BakefileCommand(Command):
    name = "bakefile"
    help = "Write one docker-bake.json for the selected packages"
    description = (
        "Write a Docker Buildx Bake file with one target per package that builds an "
        "image (and a 'default' group with all of them), for 'docker buildx bake' "
        "in CI. Paths are absolute: generate it where you build."
    )

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        add_package_args(parser)
        add_property_args(parser)
        parser.add_argument(
            "-o", "--output", type=Path, help="Write to this file (default: print to stdout)"
        )

    def run(self, args: argparse.Namespace, app: App) -> int:
        engine = app.engine()
        options = run_options(args, [])
        workspace = engine.load_workspace(app.directory, options)
        packages = workspace.select(
            options.packages, all_packages=options.all_packages, cwd=app.directory
        )
        bake = BakeFile()
        for package in packages:
            registry = engine.package_registry(package, workspace)
            docker = registry.providers.get("docker")
            if not isinstance(docker, DockerProvider):
                continue
            ctx = engine.create_context(package, workspace, registry, options, {})
            if docker.config(ctx).enabled:
                bake.targets.append(docker.build_request(ctx, at_plan_time=True).bake_target())
        if not bake.targets:
            raise ConfigError("None of the selected packages builds a Docker image")
        if args.output:
            path = bake.write((app.directory / args.output).resolve())
            app.console.info(f"Wrote {path} ({len(bake.targets)} targets)")
        else:
            app.console.out(json.dumps(bake.to_dict(), indent=2))
        return 0
