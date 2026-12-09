from __future__ import annotations

import textwrap
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest


@pytest.fixture
def write(tmp_path: Path) -> Callable[[str, str], Path]:
    """Write a dedented file under tmp_path and return its path."""

    def _write(rel: str, content: str = "") -> Path:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        # newline="": LF on every OS, like a checkout with LF line endings.
        path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8", newline="")
        return path

    return _write


class FakeImage:
    def __init__(self) -> None:
        self.id = "sha256:imageid"
        self.extra_tags: list[tuple[str, str]] = []

    def tag(self, repo: str, tag: str) -> None:
        self.extra_tags.append((repo, tag))


class FakeImages:
    def __init__(self) -> None:
        self.build_calls: list[dict[str, Any]] = []
        self.push_calls: list[dict[str, Any]] = []
        self.image = FakeImage()

    def build(self, **kwargs: Any) -> tuple[FakeImage, list[Any]]:
        self.build_calls.append(kwargs)
        return self.image, []

    def push(self, **kwargs: Any) -> list[dict[str, Any]]:
        self.push_calls.append(kwargs)
        return [{"status": "pushed"}, {"aux": {"Digest": "sha256:abc123"}}]


class FakeDocker:
    def __init__(self) -> None:
        self.images = FakeImages()


@pytest.fixture
def fake_docker(monkeypatch: pytest.MonkeyPatch) -> FakeDocker:
    """Replace docker.from_env() with an in-memory fake."""
    client = FakeDocker()
    monkeypatch.setattr("docker.from_env", lambda: client)
    return client


@pytest.fixture(autouse=True)
def no_buildx(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never call the real docker CLI: builder = "auto" falls back to the
    docker-py builder (faked by ``fake_docker``). Bake and cli tests opt in."""
    from dockwriter.providers.docker import DockerCliBuilder
    from dockwriter.providers.docker.bake import Buildx

    monkeypatch.setattr(Buildx, "available", staticmethod(lambda docker="docker": False))
    monkeypatch.setattr(DockerCliBuilder, "available", lambda self: False)


@pytest.fixture(autouse=True)
def no_compose_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never call the real ``docker compose``; compose tests opt in."""
    from dockwriter.providers.compose import ComposeCli

    monkeypatch.setattr(ComposeCli, "available", staticmethod(lambda docker="docker": False))
