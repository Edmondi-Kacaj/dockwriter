"""builder = "cli": plain docker build / docker push."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dockwriter import DockerImage
from dockwriter.core.errors import ConfigError, LifecycleError
from dockwriter.providers.docker import DockerCliBuilder

from .helpers import DOCKER_APP, run

Write = Callable[[str, str], Path]


@pytest.fixture
def docker_calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake(argv: list[str], *, cwd: Path | None = None, input_text: str | None = None) -> int:
        calls.append(argv)
        return 0

    monkeypatch.setattr("dockwriter.providers.docker.bake.run_command", fake)
    monkeypatch.setattr(
        DockerCliBuilder,
        "repo_digest",
        lambda self, ref: ref.rsplit(":", 1)[0] + "@sha256:feed",
    )
    return calls


def test_build_and_push(tmp_path: Path, write: Write, docker_calls: list[list[str]]) -> None:
    config = DOCKER_APP.replace(
        "enabled = true\ntags",
        'enabled = true\nbuilder = "cli"\nbuild_args = { PY = "3.13" }\ntarget = "runtime"\ntags',
    )
    write("pyproject.toml", config + "enabled = true\n")  # [tool.dockwriter.registry]
    write("Dockerfile", "FROM scratch\n")
    result = run(tmp_path, "publish")

    build = docker_calls[0]
    assert build[:4] == ["docker", "build", "--file", str(tmp_path / "Dockerfile")]
    assert build[4:8] == ["--tag", "ghcr.io/acme/app:1.2.0", "--tag", "ghcr.io/acme/app:latest"]
    assert build[8:10] == ["--build-arg", "PY=3.13"]
    assert build[-3:-1] == ["--target", "runtime"]
    assert build[-1] == str(tmp_path)
    assert docker_calls[1:] == [
        ["docker", "push", "ghcr.io/acme/app:1.2.0"],
        ["docker", "push", "ghcr.io/acme/app:latest"],
    ]
    image = result.packages["app"].context.artifacts.require(DockerImage)
    assert image.builder == "cli"
    assert image.digest == "ghcr.io/acme/app@sha256:feed"


def test_env_var_switches_builder(
    tmp_path: Path, write: Write, docker_calls: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    write("pyproject.toml", DOCKER_APP)
    write("Dockerfile", "FROM scratch\n")
    monkeypatch.setenv("DOCKWRITER_BUILDER", "cli")
    run(tmp_path, "build")
    assert docker_calls[0][:2] == ["docker", "build"]


def test_failures_and_limits(tmp_path: Path, write: Write, monkeypatch: pytest.MonkeyPatch) -> None:
    write("Dockerfile", "FROM scratch\n")
    monkeypatch.setenv("DOCKWRITER_BUILDER", "cli")
    write(
        "pyproject.toml",
        DOCKER_APP.replace(
            "enabled = true", 'enabled = true\nplatforms = ["linux/amd64", "linux/arm64"]'
        ),
    )
    with pytest.raises(ConfigError, match="'cli' doesn't support more than one platform"):
        run(tmp_path, "build")
    write("pyproject.toml", DOCKER_APP)
    monkeypatch.setattr("dockwriter.providers.docker.bake.run_command", lambda argv, **kw: 1)
    with pytest.raises(LifecycleError, match="'docker build' failed"):
        run(tmp_path, "build")
