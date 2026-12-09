"""dockwriter: build lifecycle for Python projects and Docker images.

Public API::

    import dockwriter

    result = dockwriter.run("build", path="services/api")
    print(result.ok, [p.status for p in result.packages.values()])

    for plan in dockwriter.plan("publish", all_packages=True):
        print(plan.describe())

``Engine`` gives more control (custom registry, reporter, several runs).
"""

from dockwriter.api import load_workspace, plan, properties, run
from dockwriter.core.artifacts import (
    Artifact,
    Bundle,
    ComposeFile,
    DockerImage,
    PythonDistributions,
    RenderedFiles,
)
from dockwriter.core.context import BuildContext
from dockwriter.core.errors import (
    BuildFailed,
    ConfigError,
    DockwriterError,
    LifecycleError,
    PlanError,
)
from dockwriter.core.phases import Phase
from dockwriter.engine import Engine, RunOptions
from dockwriter.hooks import HookEvent, HookKind, after, always, around, before, on_error
from dockwriter.info import GitInfo, Info, InfoProvider, ProjectInfo
from dockwriter.operations import Operation
from dockwriter.plugins import Plugin
from dockwriter.providers import ConfiguredProvider, Provider
from dockwriter.registry import Registry
from dockwriter.reporting import Reporter
from dockwriter.results import PackageResult, RunResult, Status, StepResult
from dockwriter.steps import Plan, Step

__all__ = [
    "Artifact",
    "BuildContext",
    "BuildFailed",
    "Bundle",
    "ComposeFile",
    "ConfigError",
    "ConfiguredProvider",
    "DockerImage",
    "DockwriterError",
    "Engine",
    "GitInfo",
    "HookEvent",
    "HookKind",
    "Info",
    "InfoProvider",
    "LifecycleError",
    "Operation",
    "PackageResult",
    "Phase",
    "Plan",
    "PlanError",
    "Plugin",
    "ProjectInfo",
    "Provider",
    "PythonDistributions",
    "Registry",
    "RenderedFiles",
    "Reporter",
    "RunOptions",
    "RunResult",
    "Status",
    "Step",
    "StepResult",
    "after",
    "always",
    "around",
    "before",
    "load_workspace",
    "on_error",
    "plan",
    "properties",
    "run",
]
