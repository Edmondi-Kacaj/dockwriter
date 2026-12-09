"""Image builders: how ``docker.build`` and ``registry.push`` talk to Docker.

- ``bake``: Docker Buildx Bake (BuildKit). Multi-platform images, cache
  import/export, build secrets, SSH. The default when ``docker buildx`` works.
- ``cli``: plain ``docker build`` and ``docker push``, exactly what you would
  type. One platform; BuildKit features such as secrets and SSH work when
  Docker uses BuildKit (the default since Docker 23).
- ``docker``: the Docker Engine API through docker-py. No docker CLI needed, but
  only one platform and no cache export or secrets.

Plugins can add more (``Plugin.image_builders``), for example for Podman or kaniko.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from dockwriter.core.artifacts import DockerImage
from dockwriter.core.errors import ConfigError, LifecycleError
from dockwriter.providers.docker import bake
from dockwriter.providers.docker.bake import BakeFile, BakeTarget, Buildx, target_name

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext

BAKE_FILE = "docker-bake.json"
BAKE_METADATA = "docker-bake.metadata.json"


@dataclass
class BuildRequest:
    """Everything needed to build one package's image, from config."""

    name: str
    context: Path
    dockerfile: Path
    tags: list[str]
    args: dict[str, str] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    platforms: list[str] = field(default_factory=list)
    target: str | None = None
    cache_from: list[str] = field(default_factory=list)
    cache_to: list[str] = field(default_factory=list)
    secrets: list[str] = field(default_factory=list)
    ssh: list[str] = field(default_factory=list)
    pull: bool = False
    no_cache: bool = False

    @property
    def multi_platform(self) -> bool:
        return len(self.platforms) > 1

    def bake_target(self) -> BakeTarget:
        return BakeTarget(
            name=target_name(self.name),
            context=str(self.context),
            dockerfile=str(self.dockerfile),
            tags=list(self.tags),
            args=dict(self.args),
            labels=dict(self.labels),
            platforms=list(self.platforms),
            target=self.target,
            cache_from=list(self.cache_from),
            cache_to=list(self.cache_to),
            secret=list(self.secrets),
            ssh=list(self.ssh),
            pull=self.pull,
            no_cache=self.no_cache,
        )


@dataclass
class RegistryAuth:
    username: str
    password: str


class ImageBuilder(ABC):
    """Builds and pushes images. Selected with ``[tool.dockwriter.docker] builder``."""

    name: ClassVar[str]
    description: ClassVar[str] = ""

    def available(self) -> bool:
        """Whether this builder can run on this machine (used by ``builder = "auto"``)."""
        return True

    def check(self, ctx: BuildContext, request: BuildRequest) -> None:  # noqa: B027
        """Reject options this builder can't do, at plan time. Raise ``ConfigError``."""

    @abstractmethod
    def build(self, ctx: BuildContext, request: BuildRequest, image: DockerImage) -> None:
        """Build the image; fill in ``image.image_id`` when known."""

    @abstractmethod
    def push(
        self,
        ctx: BuildContext,
        request: BuildRequest,
        image: DockerImage,
        auth: RegistryAuth | None,
    ) -> str | None:
        """Push every tag; return the digest ref (``repo@sha256:...``) if known."""


def _repository(ref: str) -> str:
    """``ghcr.io/acme/api:1.0`` -> ``ghcr.io/acme/api``."""
    last = ref.rsplit("/", 1)[-1]
    return ref.rsplit(":", 1)[0] if ":" in last else ref


def registry_host(ref: str) -> str | None:
    """The registry host of an image ref, or None for Docker Hub."""
    first = ref.split("/", 1)[0]
    if "/" in ref and ("." in first or ":" in first or first == "localhost"):
        return first
    return None


class BakeBuilder(ImageBuilder):
    """Builds with ``docker buildx bake`` from ``target/docker-bake.json``."""

    name = "bake"
    description = "Docker Buildx Bake (BuildKit)"

    def __init__(self, buildx: Buildx | None = None) -> None:
        self.buildx = buildx or Buildx()

    def available(self) -> bool:
        return Buildx.available(self.buildx.docker)

    def write_file(self, ctx: BuildContext, request: BuildRequest) -> Path:
        return BakeFile([request.bake_target()]).write(ctx.paths.target / BAKE_FILE)

    def _run(
        self, ctx: BuildContext, request: BuildRequest, *, push: bool, load: bool
    ) -> dict[str, Any]:
        file = self.write_file(ctx, request)
        target = target_name(request.name)
        metadata = self.buildx.bake(
            file,
            [target],
            metadata_file=ctx.paths.target / BAKE_METADATA,
            push=push,
            load=load,
            cwd=ctx.paths.root,
            allow_read=_outside(ctx.paths.root, [request.context, request.dockerfile.parent]),
            what=f"[{ctx.name}] docker.build" if not push else f"[{ctx.name}] registry.push",
        )
        entry = metadata.get(target, {})
        return entry if isinstance(entry, dict) else {}

    def build(self, ctx: BuildContext, request: BuildRequest, image: DockerImage) -> None:
        # A multi-platform image can't be loaded into the local Docker engine;
        # it stays in the BuildKit cache until registry.push pushes it.
        meta = self._run(ctx, request, push=False, load=not request.multi_platform)
        image.image_id = meta.get("containerimage.config.digest") or image.image_id

    def push(
        self,
        ctx: BuildContext,
        request: BuildRequest,
        image: DockerImage,
        auth: RegistryAuth | None,
    ) -> str | None:
        host = registry_host(image.ref)
        if auth is not None:
            self.buildx.login(host or "docker.io", auth.username, auth.password)
        meta = self._run(ctx, request, push=True, load=False)
        digest = meta.get("containerimage.digest")
        return f"{_repository(image.ref)}@{digest}" if digest else None


def _outside(root: Path, paths: list[Path]) -> list[Path]:
    """The folders in ``paths`` that aren't inside ``root``, without duplicates."""
    found: list[Path] = []
    for path in paths:
        resolved = path.resolve()
        if not resolved.is_relative_to(root.resolve()) and resolved not in found:
            found.append(resolved)
    return found


class DockerCliBuilder(ImageBuilder):
    """Builds with ``docker build`` and pushes with ``docker push``."""

    name = "cli"
    description = "docker build / docker push"

    def __init__(self, docker: str = "docker") -> None:
        self.docker = docker

    def available(self) -> bool:
        return shutil.which(self.docker) is not None

    def check(self, ctx: BuildContext, request: BuildRequest) -> None:
        unsupported = [
            label
            for label, used in (
                ("more than one platform", request.multi_platform),
                ("cache_to", bool(request.cache_to)),
            )
            if used
        ]
        if unsupported:
            raise ConfigError(
                f"[{ctx.name}] builder 'cli' doesn't support {', '.join(unsupported)}. "
                'Use builder = "bake" (needs docker buildx).'
            )

    def build_command(self, request: BuildRequest) -> list[str]:
        """The ``docker build`` command line for ``request``."""
        argv = [self.docker, "build", "--file", str(request.dockerfile)]
        for tag in request.tags:
            argv += ["--tag", tag]
        for key, value in request.args.items():
            argv += ["--build-arg", f"{key}={value}"]
        for key, value in request.labels.items():
            argv += ["--label", f"{key}={value}"]
        if request.target:
            argv += ["--target", request.target]
        if request.platforms:
            argv += ["--platform", request.platforms[0]]
        for source in request.cache_from:
            argv += ["--cache-from", source]
        for secret in request.secrets:
            argv += ["--secret", secret]
        for ssh in request.ssh:
            argv += ["--ssh", ssh]
        if request.pull:
            argv.append("--pull")
        if request.no_cache:
            argv.append("--no-cache")
        argv.append(str(request.context))
        return argv

    def build(self, ctx: BuildContext, request: BuildRequest, image: DockerImage) -> None:
        if bake.run_command(self.build_command(request), cwd=ctx.paths.root) != 0:
            raise LifecycleError(f"[{ctx.name}] docker.build: 'docker build' failed")

    def push(
        self,
        ctx: BuildContext,
        request: BuildRequest,
        image: DockerImage,
        auth: RegistryAuth | None,
    ) -> str | None:
        if auth is not None:
            Buildx(self.docker).login(
                registry_host(image.ref) or "docker.io", auth.username, auth.password
            )
        for ref in image.tags:
            if bake.run_command([self.docker, "push", ref]) != 0:
                raise LifecycleError(f"[{ctx.name}] registry.push: 'docker push {ref}' failed")
        return self.repo_digest(image.ref)

    def repo_digest(self, ref: str) -> str | None:
        """``repo@sha256:...`` of a pushed image, from ``docker image inspect``."""
        argv = [self.docker, "image", "inspect", "--format", "{{json .RepoDigests}}", ref]
        try:
            out = subprocess.run(argv, capture_output=True, text=True, check=False).stdout
        except OSError:
            return None
        repo = _repository(ref)
        try:
            digests = json.loads(out or "[]")
        except ValueError:
            return None
        return next((d for d in digests if d.startswith(f"{repo}@")), None)


class DockerPyBuilder(ImageBuilder):
    """Builds with the Docker Engine API (docker-py). No buildx required."""

    name = "docker"
    description = "Docker Engine API (classic builder)"

    def check(self, ctx: BuildContext, request: BuildRequest) -> None:
        unsupported = [
            label
            for label, used in (
                ("more than one platform", request.multi_platform),
                ("cache_to", bool(request.cache_to)),
                ("secrets", bool(request.secrets)),
                ("ssh", bool(request.ssh)),
            )
            if used
        ]
        if unsupported:
            raise ConfigError(
                f"[{ctx.name}] builder 'docker' doesn't support {', '.join(unsupported)}. "
                'Use builder = "bake" (needs docker buildx).'
            )

    def build(self, ctx: BuildContext, request: BuildRequest, image: DockerImage) -> None:
        import docker
        from docker.errors import APIError, BuildError, DockerException

        kwargs: dict[str, Any] = {
            "path": str(request.context),
            "dockerfile": str(request.dockerfile),
            "tag": image.ref,
            "buildargs": request.args or None,
            "labels": request.labels or None,
            "target": request.target,
            "cache_from": request.cache_from or None,
            "pull": request.pull,
            "nocache": request.no_cache,
            "rm": True,
        }
        if request.platforms:
            kwargs["platform"] = request.platforms[0]
        kwargs = {k: v for k, v in kwargs.items() if v is not None}
        try:
            client = docker.from_env()
            built, _ = client.images.build(**kwargs)
            for extra in image.tags[1:]:
                repo, tag = extra.rsplit(":", 1)
                built.tag(repo, tag=tag)
        except (DockerException, APIError, BuildError) as exc:
            raise LifecycleError(f"[{ctx.name}] Docker build failed: {exc}") from exc
        image.image_id = built.id

    def push(
        self,
        ctx: BuildContext,
        request: BuildRequest,
        image: DockerImage,
        auth: RegistryAuth | None,
    ) -> str | None:
        import docker
        from docker.errors import APIError, DockerException

        digest: str | None = None
        try:
            client = docker.from_env()
            for ref in image.tags:
                repo, tag = ref.rsplit(":", 1)
                kwargs: dict[str, Any] = {
                    "repository": repo,
                    "tag": tag,
                    "stream": True,
                    "decode": True,
                }
                if auth:
                    kwargs["auth_config"] = {"username": auth.username, "password": auth.password}
                for event in client.images.push(**kwargs):
                    if not isinstance(event, dict):
                        continue
                    if "error" in event:
                        raise LifecycleError(
                            f"[{ctx.name}] Push failed for '{ref}': {event['error']}"
                        )
                    aux = event.get("aux")
                    if digest is None and isinstance(aux, dict) and "Digest" in aux:
                        digest = f"{repo}@{aux['Digest']}"
        except (DockerException, APIError) as exc:
            raise LifecycleError(f"[{ctx.name}] Failed pushing image: {exc}") from exc
        return digest


def env_auth(username_env: str, password_env: str) -> RegistryAuth | None:
    """Registry credentials from environment variables (CI_REGISTRY_* as fallback)."""
    user = os.environ.get(username_env) or os.environ.get("CI_REGISTRY_USER")
    pwd = os.environ.get(password_env) or os.environ.get("CI_REGISTRY_PASSWORD")
    return RegistryAuth(user, pwd) if user and pwd else None
