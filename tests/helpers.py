from __future__ import annotations

from pathlib import Path
from typing import Any

from dockwriter import Engine, RunOptions, RunResult


def run(start: Path, *phases: str, **options: Any) -> RunResult:
    return Engine().run(start, RunOptions(phases=list(phases), **options))


APP = """
[project]
name = "app"
version = "1.2.0"

[tool.dockwriter]
"""

DOCKER_APP = """
[project]
name = "app"
version = "1.2.0"

[tool.dockwriter.docker]
enabled = true
tags = ["${project.version}", "latest"]

[tool.dockwriter.registry]
url = "ghcr.io/acme"
"""
