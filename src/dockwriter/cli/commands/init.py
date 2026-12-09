"""``dockwriter init``: look at the project and write a starter config."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from dockwriter.cli.command import Command
from dockwriter.config.loader import MANIFEST_FILE, load_toml, read_manifest
from dockwriter.core.errors import ConfigError
from dockwriter.providers.python.toolchains import PythonProject, pick_toolchain

if TYPE_CHECKING:
    from dockwriter.cli.app import App
    from dockwriter.registry import Registry


@dataclass
class Detected:
    """What ``init`` found in one folder."""

    folder: Path
    pyproject: bool
    dockerfile: bool
    toolchain: str | None = None
    tests: bool = False
    ruff: bool = False
    members: list[Path] = field(default_factory=list)
    """uv workspace members (only at a workspace root)."""

    @classmethod
    def scan(cls, folder: Path, registry: Registry, *, root: Path | None = None) -> Detected:
        pyproject = folder / "pyproject.toml"
        data = load_toml(pyproject) if pyproject.is_file() else {}
        project = PythonProject(folder, root or folder, data)
        chain = pick_toolchain(registry.toolchains, project) if project.is_python else None
        found = cls(
            folder=folder,
            pyproject=pyproject.is_file(),
            dockerfile=(folder / "Dockerfile").is_file(),
            toolchain=chain.name if chain else None,
            tests=any((folder / d).is_dir() for d in ("tests", "test")),
            ruff="ruff" in project.tool or project.exists("ruff.toml", ".ruff.toml"),
        )
        patterns = project.tool.get("uv", {}).get("workspace", {}).get("members", [])
        found.members = sorted(
            {m for p in patterns for m in folder.glob(p) if (m / "pyproject.toml").is_file()}
        )
        return found

    def summary(self) -> str:
        bits = [f"{self.toolchain} project" if self.toolchain else "no Python project"]
        if self.dockerfile:
            bits.append("Dockerfile")
        if self.tests:
            bits.append("tests")
        if self.ruff:
            bits.append("ruff")
        if self.members:
            bits.append(f"uv workspace with {len(self.members)} members")
        return ", ".join(bits)


def starter_config(
    prefix: str, found: Detected, *, registry: str | None = None, workspace: bool = False
) -> str:
    """Starter config with tables under ``prefix`` (``tool.dockwriter`` or ``dockwriter``)."""
    lines: list[str] = []
    if workspace:
        lines += [
            f"[{prefix}.workspace]",
            "# skip = []                 # steps to skip in every package",
            "# properties = {}           # values for ${...} in every package",
            "",
        ]
        return "\n".join(lines)
    lines += [
        f"[{prefix}]",
        '# default_phases = ["build"]   # what plain `dockwriter run` does',
        "# depends_on = []              # packages to build first",
        "",
    ]

    def table(name: str, body: list[str], *, on: bool) -> None:
        mark = "" if on else "# "
        lines.append(f"{mark}[{prefix}.{name}]")
        lines.extend(f"{mark}{line}" for line in body)
        lines.append("")

    if found.toolchain:
        checks = []
        if found.ruff:
            checks.append("ruff")
        if found.tests:
            checks.append("pytest")
        lines.append(
            f"# Python: {found.toolchain} runs "
            + (" and ".join(checks) if checks else "lint and tests when you add them")
            + ". Change it here:"
        )
        table(
            "python",
            [
                f'toolchain = "{found.toolchain}"',
                'test = "auto"          # true, false or auto',
                'lint = "auto"',
                "typecheck = false",
                "build = false          # wheel + sdist into target/dist",
            ],
            on=False,
        )
    table(
        "docker",
        ["enabled = true", 'tags = ["${project.version}", "latest"]'],
        on=found.dockerfile,
    )
    table(
        "registry",
        ["enabled = true", f'url = "{registry or "ghcr.io/your-org"}"'],
        on=bool(registry and found.dockerfile),
    )
    table(
        "compose",
        ["enabled = true          # writes target/compose.yaml with the built images"],
        on=False,
    )
    return "\n".join(lines)


class InitCommand(Command):
    name = "init"
    help = "Look at this project and add a starter dockwriter config"
    description = (
        "Detects uv/poetry/pip, a Dockerfile, tests and ruff, and adds a "
        "[tool.dockwriter] section to pyproject.toml (or a dockwriter.toml when "
        "there is no pyproject.toml). At a uv workspace root it also configures "
        "every member."
    )

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--print", action="store_true", dest="print_only", help="Print, don't write"
        )
        parser.add_argument(
            "--registry", metavar="URL", help="Registry to push to, e.g. ghcr.io/acme"
        )

    def run(self, args: argparse.Namespace, app: App) -> int:
        folder: Path = app.directory
        manifest = read_manifest(folder)
        if manifest.has_config:
            where = ", ".join(str(f) for f in manifest.files)
            raise ConfigError(f"dockwriter is already configured in {where}")

        found = Detected.scan(folder, app.registry)
        app.console.info(f"Found: {found.summary()}")
        writes: list[tuple[Path, str, str]] = []  # (file, new content, shown text)

        if found.members:
            writes.append(self._plan_write(folder, found, args, workspace=True))
            for member in found.members:
                if read_manifest(member).has_config:
                    app.console.info(f"  {member.relative_to(folder)}: already configured")
                    continue
                sub = Detected.scan(member, app.registry, root=folder)
                writes.append(self._plan_write(member, sub, args))
        else:
            writes.append(self._plan_write(folder, found, args))

        for target, content, shown in writes:
            if args.print_only:
                if len(writes) > 1:
                    app.console.out(f"# {target.relative_to(folder)}")
                app.console.out(shown.rstrip("\n") + "\n")
                continue
            target.write_text(content, encoding="utf-8", newline="")
            read_manifest(target.parent)  # must still parse
            app.console.info(f"Wrote {target}")
        if not args.print_only:
            app.console.info("Next: dockwriter plan build    (see what would run)")
            app.console.info("      dockwriter build         (run it)")
        return 0

    @staticmethod
    def _plan_write(
        folder: Path, found: Detected, args: argparse.Namespace, *, workspace: bool = False
    ) -> tuple[Path, str, str]:
        if found.pyproject:
            target = folder / "pyproject.toml"
            text = starter_config(
                "tool.dockwriter", found, registry=args.registry, workspace=workspace
            )
            existing = target.read_text(encoding="utf-8")
            return target, existing.rstrip("\n") + "\n\n" + text, text
        target = folder / MANIFEST_FILE
        header = f'[package]\nname = "{folder.name}"\nversion = "0.1.0"\n\n'
        text = header + starter_config("dockwriter", found, registry=args.registry)
        return target, text, text
