from __future__ import annotations

import io
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from dockwriter.cli import App
from dockwriter.core.artifacts import DockerImage
from dockwriter.core.errors import ConfigError, LifecycleError
from dockwriter.providers.docker.bake import Buildx, target_name
from dockwriter.providers.docker.builders import registry_host

from .conftest import FakeDocker
from .helpers import DOCKER_APP, run

Write = Callable[[str, str], Path]


class FakeBuildx:
    """Records docker CLI calls and writes bake metadata like buildx does."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.inputs: list[str | None] = []
        self.exit_code = 0

    def __call__(
        self, argv: list[str], *, cwd: Path | None = None, input_text: str | None = None
    ) -> int:
        self.calls.append(argv)
        self.inputs.append(input_text)
        if argv[1:3] == ["buildx", "bake"] and self.exit_code == 0:
            meta = Path(argv[argv.index("--metadata-file") + 1])
            target = argv[-1]
            meta.write_text(
                json.dumps(
                    {
                        target: {
                            "containerimage.config.digest": "sha256:config",
                            "containerimage.digest": "sha256:pushed"
                            if "--push" in argv
                            else "sha256:local",
                        }
                    }
                )
            )
        return self.exit_code

    def bakes(self) -> list[list[str]]:
        return [c for c in self.calls if c[1:3] == ["buildx", "bake"]]


@pytest.fixture
def buildx(monkeypatch: pytest.MonkeyPatch) -> FakeBuildx:
    fake = FakeBuildx()
    monkeypatch.setattr(Buildx, "available", staticmethod(lambda docker="docker": True))
    monkeypatch.setattr("dockwriter.providers.docker.bake.run_command", fake)
    return fake


DOCKER_EXTRA = """
platforms = ["linux/amd64"]
cache_from = ["type=registry,ref=ghcr.io/acme/app:cache"]
cache_to = ["type=inline"]
secrets = ["id=npm,env=NPM_TOKEN"]
target = "runtime"
labels = { team = "core-${project.name}" }
build_args = { PY = "3.13", VERSION = "${project.version}" }
"""


def _app(write: Write, docker_extra: str = "", registry_enabled: bool = False) -> None:
    text = DOCKER_APP.replace(
        "[tool.dockwriter.registry]", docker_extra + "[tool.dockwriter.registry]"
    )
    if registry_enabled:
        text += "enabled = true\n"
    write("pyproject.toml", text)
    write("Dockerfile", "FROM scratch\n")


def test_auto_uses_bake_and_writes_the_bake_file(
    tmp_path: Path, write: Write, buildx: FakeBuildx
) -> None:
    _app(write, DOCKER_EXTRA)
    result = run(tmp_path, "build", properties={"git.commit": "abc123"})

    (call,) = buildx.bakes()
    assert call[-2:] == ["--load", "app"]
    bake = json.loads((tmp_path / "target/docker-bake.json").read_text())
    assert bake["group"] == {"default": {"targets": ["app"]}}
    target = bake["target"]["app"]
    assert target["context"] == str(tmp_path)
    assert target["dockerfile"] == str(tmp_path / "Dockerfile")
    assert target["tags"] == ["ghcr.io/acme/app:1.2.0", "ghcr.io/acme/app:latest"]
    assert target["args"] == {"PY": "3.13", "VERSION": "1.2.0"}
    assert target["platforms"] == ["linux/amd64"]
    assert target["target"] == "runtime"
    assert target["cache-from"] == ["type=registry,ref=ghcr.io/acme/app:cache"]
    assert target["cache-to"] == ["type=inline"]
    assert target["secret"] == ["id=npm,env=NPM_TOKEN"]
    assert target["labels"]["team"] == "core-app"
    assert target["labels"]["org.opencontainers.image.version"] == "1.2.0"
    assert target["labels"]["org.opencontainers.image.revision"] == "abc123"

    image = result.packages["app"].context.artifacts.require(DockerImage)  # type: ignore[union-attr]
    assert (image.builder, image.image_id) == ("bake", "sha256:config")


def test_context_outside_the_package_is_allowed(
    tmp_path: Path, write: Write, buildx: FakeBuildx
) -> None:
    pkg = tmp_path / "services" / "app"
    write(
        "services/app/pyproject.toml",
        DOCKER_APP.replace(
            "[tool.dockwriter.registry]", 'context = "../.."\n[tool.dockwriter.registry]'
        ),
    )
    write("services/app/Dockerfile", "FROM scratch\n")
    run(pkg, "build")
    (call,) = buildx.bakes()
    assert f"--allow=fs.read={tmp_path.resolve()}" in call


def test_context_inside_the_package_needs_no_allow(
    tmp_path: Path, write: Write, buildx: FakeBuildx
) -> None:
    _app(write)
    run(tmp_path, "build")
    assert not [a for a in buildx.bakes()[0] if a.startswith("--allow")]


def test_multi_platform_is_not_loaded(tmp_path: Path, write: Write, buildx: FakeBuildx) -> None:
    _app(write, 'platforms = ["linux/amd64", "linux/arm64"]\n')
    run(tmp_path, "build")
    assert "--load" not in buildx.bakes()[0]


def test_publish_pushes_with_bake_and_logs_in(
    tmp_path: Path, write: Write, buildx: FakeBuildx, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOCKWRITER_REGISTRY_USERNAME", "bot")
    monkeypatch.setenv("DOCKWRITER_REGISTRY_PASSWORD", "s3cret")
    _app(write, registry_enabled=True)
    result = run(tmp_path, "publish")

    _build, push = buildx.bakes()
    assert "--push" in push and "--load" not in push
    login = next(c for c in buildx.calls if c[1] == "login")
    assert login[2] == "ghcr.io" and "s3cret" not in login
    assert "s3cret" in buildx.inputs  # password goes through stdin
    ctx = result.packages["app"].context
    assert ctx is not None
    assert ctx.properties["image.digest"] == "ghcr.io/acme/app@sha256:pushed"


def test_bake_failure(tmp_path: Path, write: Write, buildx: FakeBuildx) -> None:
    _app(write)
    buildx.exit_code = 17
    with pytest.raises(LifecycleError, match="exited with code 17"):
        run(tmp_path, "build")


def test_dry_run_calls_nothing(tmp_path: Path, write: Write, buildx: FakeBuildx) -> None:
    _app(write)
    run(tmp_path, "build", dry_run=True)
    assert buildx.calls == []


def test_explicit_docker_builder(
    tmp_path: Path, write: Write, buildx: FakeBuildx, fake_docker: FakeDocker
) -> None:
    _app(write, 'builder = "docker"\ntarget = "runtime"\n')
    run(tmp_path, "build")
    assert buildx.calls == []
    assert fake_docker.images.build_calls[0]["target"] == "runtime"


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ('builder = "docker"\nplatforms = ["linux/amd64", "linux/arm64"]\n', "more than one"),
        ('builder = "docker"\nsecrets = ["id=x"]\n', "secrets"),
        ('builder = "kaniko"\n', "Unknown docker builder 'kaniko'"),
    ],
)
def test_builder_config_errors(tmp_path: Path, write: Write, extra: str, message: str) -> None:
    _app(write, extra)
    with pytest.raises(ConfigError, match=message):
        run(tmp_path, "validate")


def test_auto_without_buildx_falls_back(
    tmp_path: Path, write: Write, fake_docker: FakeDocker
) -> None:
    _app(write)
    result = run(tmp_path, "build")
    ctx = result.packages["app"].context
    assert ctx is not None and ctx.artifacts.require(DockerImage).builder == "docker"


def test_bakefile_command(tmp_path: Path, write: Write) -> None:
    write(
        "pyproject.toml",
        '[project]\nname = "root"\nversion = "1"\n[tool.uv.workspace]\nmembers = ["svc/*"]\n',
    )
    for name in ("my-api", "worker"):
        write(
            f"svc/{name}/pyproject.toml",
            f'[project]\nname = "{name}"\nversion = "2.0"\n'
            "[tool.dockwriter.docker]\nenabled = true\n",
        )
        write(f"svc/{name}/Dockerfile", "FROM scratch\n")
    write("svc/docs/pyproject.toml", '[project]\nname = "docs"\nversion = "1"\n[tool.dockwriter]\n')

    out, err = io.StringIO(), io.StringIO()
    code = App(stdout=out, stderr=err).main(["-C", str(tmp_path), "bakefile", "--all"])
    assert code == 0, err.getvalue()
    data: dict[str, Any] = json.loads(out.getvalue())
    assert data["group"]["default"]["targets"] == ["my-api", "worker"]
    assert data["target"]["my-api"]["tags"] == ["my-api:2.0"]

    code = App(stdout=out, stderr=err).main(
        ["-C", str(tmp_path), "bakefile", "-p", "worker", "-o", "bake.json"]
    )
    assert code == 0
    assert list(json.loads((tmp_path / "bake.json").read_text())["target"]) == ["worker"]


def test_helpers() -> None:
    assert target_name("my.api/x") == "my_api_x"
    assert registry_host("ghcr.io/acme/api:1") == "ghcr.io"
    assert registry_host("localhost:5000/api:1") == "localhost:5000"
    assert registry_host("acme/api:1") is None
