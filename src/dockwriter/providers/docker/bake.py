"""Docker Buildx Bake: the bake file format and the ``docker buildx bake`` command.

A bake file describes build targets (context, Dockerfile, tags, platforms,
cache...) in JSON; ``docker buildx bake`` builds them with BuildKit, in
parallel, and writes a metadata file with the resulting digests.
"""

from __future__ import annotations

import functools
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dockwriter.core.errors import LifecycleError

DEFAULT_GROUP = "default"


def target_name(name: str) -> str:
    """A valid bake target name for a package name (letters, digits, ``_``, ``-``)."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", name)


@dataclass
class BakeTarget:
    """One ``target`` in a bake file."""

    name: str
    context: str
    dockerfile: str
    tags: list[str] = field(default_factory=list)
    args: dict[str, str] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    platforms: list[str] = field(default_factory=list)
    target: str | None = None
    cache_from: list[str] = field(default_factory=list)
    cache_to: list[str] = field(default_factory=list)
    secret: list[str] = field(default_factory=list)
    ssh: list[str] = field(default_factory=list)
    pull: bool = False
    no_cache: bool = False

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "context": self.context,
            "dockerfile": self.dockerfile,
            "tags": self.tags,
        }
        optional: dict[str, Any] = {
            "args": self.args,
            "labels": self.labels,
            "platforms": self.platforms,
            "target": self.target,
            "cache-from": self.cache_from,
            "cache-to": self.cache_to,
            "secret": self.secret,
            "ssh": self.ssh,
            "pull": self.pull or None,
            "no-cache": self.no_cache or None,
        }
        data.update({k: v for k, v in optional.items() if v})
        return data


@dataclass
class BakeFile:
    """A bake file: targets plus a ``default`` group that builds all of them."""

    targets: list[BakeTarget] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "group": {DEFAULT_GROUP: {"targets": [t.name for t in self.targets]}},
            "target": {t.name: t.to_dict() for t in self.targets},
        }

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8", newline="\n")
        return path


def run_command(argv: list[str], *, cwd: Path | None = None, input_text: str | None = None) -> int:
    """Run a command with output going to the terminal. Tests replace this."""
    return subprocess.run(argv, cwd=cwd, input=input_text, text=True, check=False).returncode


class Buildx:
    """The ``docker buildx`` command line."""

    def __init__(self, docker: str = "docker") -> None:
        self.docker = docker

    @staticmethod
    @functools.cache
    def available(docker: str = "docker") -> bool:
        """Whether ``docker buildx`` works here (checked once per process)."""
        try:
            result = subprocess.run(
                [docker, "buildx", "version"], capture_output=True, check=False, timeout=20
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0

    def bake(
        self,
        file: Path,
        targets: list[str],
        *,
        metadata_file: Path,
        push: bool = False,
        load: bool = False,
        cwd: Path | None = None,
        allow_read: list[Path] | None = None,
        what: str = "bake",
    ) -> dict[str, Any]:
        """Run ``docker buildx bake`` and return the metadata per target.

        ``allow_read`` lists folders outside ``cwd`` that the build reads (a
        context such as ``../..``); recent buildx refuses them without
        ``--allow=fs.read=<path>``.

        Raises:
            LifecycleError: If the command fails or isn't installed.
        """
        argv = [self.docker, "buildx", "bake", "--file", str(file)]
        argv += ["--metadata-file", str(metadata_file)]
        argv += [f"--allow=fs.read={path}" for path in allow_read or []]
        if push:
            argv.append("--push")
        elif load:
            argv.append("--load")
        argv += targets
        metadata_file.unlink(missing_ok=True)
        try:
            code = run_command(argv, cwd=cwd)
        except FileNotFoundError as exc:
            raise LifecycleError(f"{what}: '{self.docker}' is not installed") from exc
        if code != 0:
            raise LifecycleError(f"{what}: 'docker buildx bake' exited with code {code}")
        if not metadata_file.is_file():
            return {}
        data = json.loads(metadata_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}

    def login(self, registry: str, username: str, password: str) -> None:
        """``docker login`` with the password on stdin.

        Raises:
            LifecycleError: If login fails.
        """
        argv = [self.docker, "login", registry, "--username", username, "--password-stdin"]
        if run_command(argv, input_text=password) != 0:
            raise LifecycleError(f"docker login to '{registry}' failed")
