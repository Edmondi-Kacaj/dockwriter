"""The Python API: the same things the CLI does, as functions.

    import dockwriter

    result = dockwriter.run("build", path="services/api")
    for package in result.packages.values():
        print(package.name, package.status, package.duration)

    for plan in dockwriter.plan("publish", all_packages=True):
        print(plan.describe())

For more control (a custom registry, several runs sharing loaded plugins)
use ``Engine`` directly; these functions are thin wrappers around it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from dockwriter.core.properties import PropertyValue
from dockwriter.engine import Engine, RunOptions
from dockwriter.registry import Registry
from dockwriter.reporting import Reporter
from dockwriter.results import RunResult
from dockwriter.steps.plan import Plan
from dockwriter.workspace.workspace import Workspace

PathLike = str | Path


def _options(
    phases: Iterable[str],
    *,
    packages: Iterable[str] | None,
    all_packages: bool,
    only: bool,
    skip: Iterable[str],
    properties: Mapping[str, str] | None,
    version: str | None,
    clean: bool = True,
    dry_run: bool = False,
    keep_going: bool = False,
    profiles: Iterable[str] = (),
) -> RunOptions:
    return RunOptions(
        phases=list(phases),
        packages=list(packages or []),
        all_packages=all_packages,
        only=only,
        skip=list(skip),
        properties=dict(properties or {}),
        version=version,
        clean=clean,
        dry_run=dry_run,
        keep_going=keep_going,
        profiles=list(profiles),
    )


def run(
    *phases: str,
    path: PathLike = ".",
    packages: Iterable[str] | None = None,
    all_packages: bool = False,
    only: bool = False,
    skip: Iterable[str] = (),
    properties: Mapping[str, str] | None = None,
    version: str | None = None,
    clean: bool = True,
    dry_run: bool = False,
    keep_going: bool = False,
    profiles: Iterable[str] = (),
    reporter: Reporter | None = None,
    registry: Registry | None = None,
) -> RunResult:
    """Run lifecycle phases, like ``dockwriter run``.

    Args:
        phases: Phases to run. Each runs the phases before it too, unless
            ``only``. None given: the package's ``default_phases``, or all.
        path: A folder inside the workspace. Without ``packages`` or
            ``all_packages``, the package containing it is built.
        packages: Package names to build.
        all_packages: Build every package.
        only: Run exactly the given phases.
        skip: Step names or globs to skip.
        properties: Extra properties (highest priority, like ``--set``).
        version: Override every package's version.
        clean: Empty ``target/`` first.
        dry_run: Run without side effects.
        keep_going: After a package fails, still build the ones that don't
            depend on it.
        profiles: Profiles to use (``-P``), e.g. ``["prod"]``.
        reporter: Receives progress events.
        registry: Plugins to use. Default: everything installed.

    Raises:
        DockwriterError: On the first failure (``error.result`` holds what ran),
            or ``BuildFailed`` at the end of a ``keep_going`` run.
    """
    options = _options(
        phases,
        packages=packages,
        all_packages=all_packages,
        only=only,
        skip=skip,
        properties=properties,
        version=version,
        clean=clean,
        dry_run=dry_run,
        keep_going=keep_going,
        profiles=profiles,
    )
    return Engine(registry).run(Path(path), options, reporter)


def plan(
    *phases: str,
    path: PathLike = ".",
    packages: Iterable[str] | None = None,
    all_packages: bool = False,
    only: bool = False,
    skip: Iterable[str] = (),
    properties: Mapping[str, str] | None = None,
    version: str | None = None,
    profiles: Iterable[str] = (),
    registry: Registry | None = None,
) -> list[Plan]:
    """The plans ``run()`` would follow, without running anything (``dockwriter plan``).

    Raises:
        ConfigError, PlanError: If the config is invalid or the request impossible.
    """
    options = _options(
        phases,
        packages=packages,
        all_packages=all_packages,
        only=only,
        skip=skip,
        properties=properties,
        version=version,
        profiles=profiles,
    )
    return Engine(registry).plan(Path(path), options)


def load_workspace(path: PathLike = ".", *, version: str | None = None) -> Workspace:
    """The workspace containing ``path``, with its packages (``dockwriter packages``)."""
    return Workspace.load(Path(path), version_override=version)


def properties(
    package: str | None = None,
    *,
    path: PathLike = ".",
    properties: Mapping[str, str] | None = None,
    version: str | None = None,
    profiles: Iterable[str] = (),
    registry: Registry | None = None,
) -> dict[str, PropertyValue]:
    """A package's properties before the run starts, with where each came from
    (``dockwriter properties``). Values that steps set while running, such as
    ``image.ref``, are not included.
    """
    engine = Engine(registry)
    options = _options(
        (),
        packages=None,
        all_packages=False,
        only=False,
        skip=(),
        properties=properties,
        version=version,
        profiles=profiles,
    )
    return engine.properties(Path(path), package, options)
