"""Shell steps: run your own commands as part of the lifecycle.

```toml
[[tool.dockwriter.steps]]
name = "tests"
phase = "validate"
run = "uv run pytest -q"

[[tool.dockwriter.steps]]
name = "docker.build"            # same name as a built-in step...
override = true                  # ...replaces it
phase = "build"
run = "docker buildx bake"
```
"""

from __future__ import annotations

import os
import shlex
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import Field, RootModel

from dockwriter.config.schema import SectionModel
from dockwriter.core.paths import ensure_within
from dockwriter.core.phases import Phase
from dockwriter.core.process import run_command
from dockwriter.providers.base import ConfiguredProvider
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext

STEP_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$"


class ShellStepConfig(SectionModel):
    """One ``[[tool.dockwriter.steps]]`` entry."""

    name: str = Field(pattern=STEP_NAME_PATTERN)
    """Step name, used by ``skip``, hooks and ``after``."""
    phase: Phase
    run: str | list[str] = Field(min_length=1)
    """The command. A string is split like a shell would, unless ``shell = true``."""
    shell: bool = False
    """Run through the system shell (pipes, ``&&``, globbing)."""
    cwd: str = "."
    """Working directory, relative to the package. Must stay inside the workspace."""
    env: dict[str, str] = Field(default_factory=dict)
    after: list[str] = Field(default_factory=list)
    order: int = 100
    override: bool = False
    """Replace the step with the same name (for example a built-in one)."""
    enabled: bool = True
    description: str = ""


class ShellStepsConfig(RootModel[list[ShellStepConfig]]):
    root: list[ShellStepConfig] = []


class ShellStep(Step):
    """A step that runs one command. ``${...}`` properties are rendered in the
    command, ``cwd`` and ``env``. The command also gets ``DOCKWRITER_PACKAGE``,
    ``DOCKWRITER_VERSION``, ``DOCKWRITER_ROOT``, ``DOCKWRITER_TARGET`` and
    ``DOCKWRITER_DIST`` in its environment."""

    def __init__(self, provider: ShellProvider, config: ShellStepConfig) -> None:
        super().__init__(provider)
        self.config = config
        self.name = config.name
        self.phase = config.phase
        self.after = tuple(config.after)
        self.order = config.order
        self.override = config.override
        self.description = config.description or self._display_command()

    def _display_command(self) -> str:
        run = self.config.run
        return run if isinstance(run, str) else shlex.join(run)

    def enabled(self, ctx: BuildContext) -> bool:
        return self.config.enabled

    def _cwd(self, ctx: BuildContext) -> str:
        path = ctx.paths.source(ctx.render(self.config.cwd))
        where = f"[{ctx.name}] step '{self.name}' cwd"
        return str(ensure_within(path, ctx.paths.workspace_root, what=where, allow_root=True))

    def check(self, ctx: BuildContext) -> None:
        if "${" not in self.config.cwd:
            self._cwd(ctx)

    def command(self, ctx: BuildContext) -> str | list[str]:
        """The rendered command: a string for ``shell = true``, otherwise argv."""
        run = self.config.run
        if self.config.shell:
            return ctx.render(run if isinstance(run, str) else shlex.join(run))
        argv = shlex.split(run) if isinstance(run, str) else list(run)
        return [ctx.render(arg) for arg in argv]

    def environment(self, ctx: BuildContext) -> dict[str, str]:
        env = dict(os.environ)
        env.update(
            {
                "DOCKWRITER_PACKAGE": ctx.name,
                "DOCKWRITER_VERSION": ctx.version,
                "DOCKWRITER_ROOT": str(ctx.paths.root),
                "DOCKWRITER_TARGET": str(ctx.paths.target),
                "DOCKWRITER_DIST": str(ctx.paths.dist),
            }
        )
        env.update({key: ctx.render(value) for key, value in self.config.env.items()})
        return env

    def run(self, ctx: BuildContext) -> None:
        run_command(
            ctx,
            self.command(ctx),
            what=self.name,
            cwd=Path(self._cwd(ctx)),
            env=self.environment(ctx),
            shell=self.config.shell,
        )


class ShellProvider(ConfiguredProvider[ShellStepsConfig]):
    """Turns ``[[tool.dockwriter.steps]]`` into steps."""

    name = "shell"
    config_key = "steps"
    config_model = ShellStepsConfig

    def steps(self, ctx: BuildContext) -> list[Step]:
        return [ShellStep(self, cfg) for cfg in self.config(ctx).root]
