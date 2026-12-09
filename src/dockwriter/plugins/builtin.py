"""The built-in plugins. They are registered through the ``dockwriter.plugins``
entry point, exactly like third-party plugins."""

from __future__ import annotations

from collections.abc import Mapping
from typing import ClassVar

from dockwriter.cli.commands import (
    BakefileCommand,
    InitCommand,
    PackagesCommand,
    PhaseCommand,
    PlanCommand,
    PluginsCommand,
    PropertiesCommand,
    RunCommand,
)
from dockwriter.core.phases import Phase
from dockwriter.info import BuildInfoProvider, GitInfoProvider, ProjectInfoProvider
from dockwriter.operations import (
    CopyOperation,
    MkdirOperation,
    MoveOperation,
    Operation,
    RemoveOperation,
)
from dockwriter.plugins.base import Plugin
from dockwriter.providers.bundle import BundleProvider
from dockwriter.providers.compose import ComposeProvider
from dockwriter.providers.core import CoreProvider
from dockwriter.providers.docker import (
    BakeBuilder,
    DockerCliBuilder,
    DockerProvider,
    DockerPyBuilder,
    ImageBuilder,
    RegistryProvider,
)
from dockwriter.providers.python import (
    PipToolchain,
    PoetryToolchain,
    PythonProvider,
    Toolchain,
    UvToolchain,
)
from dockwriter.providers.resources import ResourcesProvider
from dockwriter.providers.shell import ShellProvider
from dockwriter.providers.templates import TemplatesProvider
from dockwriter.templating import JinjaEngine, SimpleEngine, TemplateEngine


class CliPlugin(Plugin):
    name = "cli"
    description = "The dockwriter commands"
    commands = (
        RunCommand,
        *(PhaseCommand(phase) for phase in Phase),
        PlanCommand,
        PackagesCommand,
        PropertiesCommand,
        PluginsCommand,
        BakefileCommand,
        InitCommand,
    )


class CorePlugin(Plugin):
    name = "core"
    description = "Config checks"
    providers = (CoreProvider,)


class InfoPlugin(Plugin):
    name = "info"
    description = "project.*, git.* and build.* properties"
    info = (ProjectInfoProvider, GitInfoProvider, BuildInfoProvider)


class FilesPlugin(Plugin):
    name = "files"
    description = "File operations and templates (simple ${...} and Jinja2)"
    providers = (ResourcesProvider, TemplatesProvider)
    template_engines: ClassVar[tuple[type[TemplateEngine], ...]] = (SimpleEngine, JinjaEngine)
    operations: ClassVar[Mapping[str, type[Operation]]] = {
        "copy": CopyOperation,
        "move": MoveOperation,
        "mkdir": MkdirOperation,
        "remove": RemoveOperation,
    }


class ShellPlugin(Plugin):
    name = "shell"
    description = "Your own commands as steps: [[tool.dockwriter.steps]]"
    providers = (ShellProvider,)


class DockerPlugin(Plugin):
    name = "docker"
    description = "Build and push Docker images (buildx bake, docker build, or the Docker API)"
    providers = (DockerProvider, RegistryProvider)
    image_builders: ClassVar[tuple[type[ImageBuilder], ...]] = (
        BakeBuilder,
        DockerCliBuilder,
        DockerPyBuilder,
    )


class ComposePlugin(Plugin):
    name = "compose"
    description = "Docker Compose files that run the images of the build"
    providers = (ComposeProvider,)


class PythonPlugin(Plugin):
    name = "python"
    description = "Lint, typecheck, test, build and publish with uv, poetry or pip"
    providers = (PythonProvider,)
    toolchains: ClassVar[tuple[type[Toolchain], ...]] = (UvToolchain, PoetryToolchain, PipToolchain)


class BundlePlugin(Plugin):
    name = "bundle"
    description = "Release zip"
    providers = (BundleProvider,)
