"""``[tool.dockwriter.python]``: lint, typecheck, test, build and publish a
Python package with its own toolchain (uv, poetry, pip...).

```toml
[tool.dockwriter.python]
toolchain = "auto"     # auto, uv, poetry, pip
lint = "auto"          # auto: when ruff is configured
test = "auto"          # auto: when there are tests
typecheck = false      # mypy
build = true           # wheel + sdist into target/dist
publish = false
```
"""

from __future__ import annotations

import os
import shlex
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from dockwriter.config.schema import SectionModel
from dockwriter.core.artifacts import PythonDistributions
from dockwriter.core.errors import ConfigError, LifecycleError
from dockwriter.core.phases import Phase
from dockwriter.core.process import run_command
from dockwriter.providers.base import ConfiguredProvider
from dockwriter.providers.python.toolchains import (
    PublishTarget,
    PythonProject,
    Toolchain,
    context_project,
    pick_toolchain,
)
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from collections.abc import Callable

    from dockwriter.core.context import BuildContext

AUTO: Literal["auto"] = "auto"
Switch = bool | Literal["auto"]


class PythonConfig(SectionModel):
    """``[tool.dockwriter.python]``. Credentials come only from environment variables."""

    toolchain: str = AUTO
    """``auto`` (uv, then poetry, then pip, by the project's files), or a name."""
    lint: Switch = AUTO
    test: Switch = AUTO
    typecheck: Switch = False
    lint_command: str | list[str] | None = None
    """Default: the ``lint`` poe task if there is one, else ``ruff check .``."""
    test_command: str | list[str] | None = None
    """Default: the ``test`` poe task if there is one, else ``pytest``."""
    typecheck_command: str | list[str] | None = None
    """Default: the ``typecheck`` poe task if there is one, else ``mypy .``."""
    build: bool = False
    """Build wheel and sdist."""
    publish: bool = False
    """Upload them in the publish phase (needs ``build``)."""
    out_dir: str | None = None
    """Where to build, relative to target/. Default: the package's ``dist_dir``."""
    publish_url: str | None = None
    username_env: str | None = None
    password_env: str | None = None
    skip_existing: bool = False
    """Skip files the index already has (a library whose version didn't change
    in this release) instead of failing."""
    check_url: str | None = None
    """uv only: the index's simple API used by ``skip_existing``. Default: the
    upload URL with ``/simple/`` (PyPI and TestPyPI are known)."""


@dataclass(frozen=True)
class Check:
    """A kind of check: what turns it on automatically and what runs by default."""

    key: Literal["lint", "test", "typecheck"]
    default: tuple[str, ...]
    detect: Callable[[PythonProject], bool]
    ok_codes: tuple[int, ...] = (0,)


def _has_tests(p: PythonProject) -> bool:
    if "pytest" in p.tool or "pytest" in p.workspace_tool:
        return True
    if any((p.root / n).exists() for n in ("pytest.ini", "conftest.py")):
        return True
    for folder in ("tests", "test"):
        d = p.root / folder
        if (d.is_dir() and any(d.rglob("test_*.py"))) or any(d.rglob("*_test.py")):
            return True
    return False


def _has_ruff(p: PythonProject) -> bool:
    return (
        "ruff" in p.tool
        or "ruff" in p.workspace_tool
        or p.exists("ruff.toml", ".ruff.toml")
        or p.mentions("ruff")
    )


def _has_mypy(p: PythonProject) -> bool:
    return "mypy" in p.tool or "mypy" in p.workspace_tool or p.exists("mypy.ini", ".mypy.ini")


CHECKS = {
    "lint": Check("lint", ("ruff", "check", "."), _has_ruff),
    # pytest exits 5 when it collects no tests: not a failure here.
    "test": Check("test", ("pytest",), _has_tests, ok_codes=(0, 5)),
    "typecheck": Check("typecheck", ("mypy", "."), _has_mypy),
}


class CheckStep(Step):
    """Runs one check (lint, typecheck or test) with the project's toolchain."""

    provider: PythonProvider
    check_kind: str

    def __init__(self, provider: PythonProvider) -> None:
        super().__init__(provider)
        self.kind = CHECKS[self.check_kind]

    def setting(self, ctx: BuildContext) -> Switch:
        value: Switch = getattr(self.provider.config(ctx), self.kind.key)
        return value

    def enabled(self, ctx: BuildContext) -> bool:
        setting = self.setting(ctx)
        if setting != AUTO:
            return bool(setting)
        project = context_project(ctx)
        return project.is_python and (
            self.kind.detect(project) or self.kind.key in project.poe_tasks()
        )

    def check(self, ctx: BuildContext) -> None:
        if not context_project(ctx).is_python:
            raise ConfigError(
                f"[{ctx.name}] [tool.dockwriter.python] {self.kind.key} = true, "
                "but this isn't a Python project (no [project] in pyproject.toml)"
            )
        self.provider.toolchain(ctx)

    def command(self, ctx: BuildContext) -> list[str]:
        cfg = self.provider.config(ctx)
        project = context_project(ctx)
        chain = self.provider.toolchain(ctx)
        explicit = getattr(cfg, f"{self.kind.key}_command")
        if explicit:
            argv = shlex.split(explicit) if isinstance(explicit, str) else list(explicit)
            argv = [ctx.render(a) for a in argv]
            if chain.executable and argv[0] == chain.executable:
                return argv  # already "uv run ..." / "poetry run ..."
            return chain.run(project, argv)
        if self.kind.key in project.poe_tasks():
            return chain.run(project, ["poe", self.kind.key])
        return chain.run(project, list(self.kind.default))

    def run(self, ctx: BuildContext) -> None:
        run_command(ctx, self.command(ctx), what=self.name, ok_codes=self.kind.ok_codes)


class LintStep(CheckStep):
    name = "python.lint"
    phase = Phase.VALIDATE
    order = 50
    check_kind = "lint"


class TypecheckStep(CheckStep):
    name = "python.typecheck"
    phase = Phase.VALIDATE
    order = 55
    check_kind = "typecheck"


class TestStep(CheckStep):
    name = "python.test"
    phase = Phase.BUILD
    order = 10
    check_kind = "test"
    __test__ = False  # not a pytest test class


class BuildDistributionsStep(Step):
    """Build wheel and sdist with the project's toolchain."""

    name = "python.build"
    phase = Phase.BUILD
    order = 30
    produces = (PythonDistributions,)
    provider: PythonProvider

    def enabled(self, ctx: BuildContext) -> bool:
        return self.provider.config(ctx).build

    def check(self, ctx: BuildContext) -> None:
        if not context_project(ctx).is_python:
            raise ConfigError(f"[{ctx.name}] python.build is on, but this isn't a Python project")
        self.provider.toolchain(ctx)

    def run(self, ctx: BuildContext) -> None:
        cfg = self.provider.config(ctx)
        out = ctx.paths.in_target(cfg.out_dir) if cfg.out_dir else ctx.paths.dist
        dists = PythonDistributions(directory=out)
        ctx.artifacts.put(dists)
        chain = self.provider.toolchain(ctx)
        if not ctx.dry_run:
            out.mkdir(parents=True, exist_ok=True)
        run_command(ctx, chain.build(context_project(ctx), out), what=self.name)
        if not ctx.dry_run:
            dists.files = sorted(
                p for p in out.iterdir() if p.is_file() and p.suffix in (".whl", ".gz")
            )


class PublishDistributionsStep(Step):
    """Upload the built distributions with the project's toolchain."""

    name = "python.publish"
    phase = Phase.PUBLISH
    order = 30
    requires = (PythonDistributions,)
    provider: PythonProvider

    def enabled(self, ctx: BuildContext) -> bool:
        cfg = self.provider.config(ctx)
        return cfg.build and cfg.publish

    def run(self, ctx: BuildContext) -> None:
        dists = ctx.artifacts.require(PythonDistributions)
        if not dists.files and not ctx.dry_run:
            raise LifecycleError(f"[{ctx.name}] Nothing to publish in {dists.directory}")
        cfg = self.provider.config(ctx)
        target = PublishTarget(
            url=ctx.render(cfg.publish_url) if cfg.publish_url else None,
            username=os.environ.get(cfg.username_env) if cfg.username_env else None,
            password=os.environ.get(cfg.password_env) if cfg.password_env else None,
            directory=dists.directory,
            skip_existing=cfg.skip_existing,
            check_url=ctx.render(cfg.check_url) if cfg.check_url else None,
        )
        chain = self.provider.toolchain(ctx)
        command = chain.publish(context_project(ctx), dists.files, target)
        run_command(ctx, command.argv, what=self.name, env={**os.environ, **command.env})


class PythonProvider(ConfiguredProvider[PythonConfig]):
    """Python checks and packaging through the project's toolchain."""

    name = "python"
    config_key = "python"
    config_model = PythonConfig

    def steps(self, ctx: BuildContext) -> list[Step]:
        return [
            LintStep(self),
            TypecheckStep(self),
            TestStep(self),
            BuildDistributionsStep(self),
            PublishDistributionsStep(self),
        ]

    def toolchain(self, ctx: BuildContext) -> Toolchain:
        """The package's toolchain.

        Raises:
            ConfigError: Unknown name, nothing detected, or its program isn't installed.
        """
        chains = ctx.registry.toolchains
        wanted = self.config(ctx).toolchain
        if wanted == AUTO:
            chain = pick_toolchain(chains, context_project(ctx))
            if chain is None:
                raise ConfigError(f"[{ctx.name}] Can't tell which Python toolchain to use")
        elif wanted in chains:
            chain = chains[wanted]
        else:
            raise ConfigError(
                f"[{ctx.name}] Unknown Python toolchain '{wanted}'. "
                f"Available: {AUTO}, {', '.join(sorted(chains))}"
            )
        if not chain.available():
            raise ConfigError(
                f"[{ctx.name}] This package uses {chain.name}, but '{chain.executable}' "
                "isn't installed. Install it, or set [tool.dockwriter.python] toolchain."
            )
        return chain
