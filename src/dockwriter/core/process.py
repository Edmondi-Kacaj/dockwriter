"""Running external commands (shell steps, toolchains)."""

from __future__ import annotations

import shlex
import subprocess
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from dockwriter.core.errors import LifecycleError

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


def run_process(
    argv: list[str] | str,
    *,
    cwd: Path,
    env: Mapping[str, str] | None = None,
    shell: bool = False,
) -> int:
    """Run a command with output going to the terminal; return its exit code.
    Tests replace this to record commands instead of running them."""
    return subprocess.run(argv, cwd=cwd, env=env, shell=shell, check=False).returncode


def run_command(
    ctx: BuildContext,
    argv: list[str] | str,
    *,
    what: str,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    shell: bool = False,
    ok_codes: Collection[int] = (0,),
) -> int:
    """Run a command for a step, honouring dry-run.

    Raises:
        LifecycleError: If the program is missing or exits with a code not in ``ok_codes``.
    """
    shown = argv if isinstance(argv, str) else shlex.join(argv)
    if ctx.dry_run:
        ctx.log.info("[%s] would run: %s", ctx.name, shown)
        return 0
    ctx.log.info("[%s] $ %s", ctx.name, shown)
    try:
        code = run_process(argv, cwd=cwd or ctx.paths.root, env=env, shell=shell)
    except FileNotFoundError as exc:
        raise LifecycleError(
            f"[{ctx.name}] Step '{what}': command not found: {exc.filename}"
        ) from exc
    if code not in ok_codes:
        raise LifecycleError(
            f"[{ctx.name}] Step '{what}' failed: '{shown}' exited with code {code}"
        )
    return code
