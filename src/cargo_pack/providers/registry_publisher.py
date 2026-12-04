from __future__ import annotations

import os

import docker
from docker.errors import APIError, DockerException

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import LifecycleError


class ContainerRegistryPublisher:
    name = "registry-publisher"

    def _auth(self, ctx: BuildContext) -> dict[str, str] | None:
        reg = ctx.config.get("registry", {})
        u_env = reg.get("username_env", "CARGO_REGISTRY_USERNAME")
        p_env = reg.get("password_env", "CARGO_REGISTRY_PASSWORD")
        user = os.environ.get(u_env) or os.environ.get("CI_REGISTRY_USER")
        pwd = os.environ.get(p_env) or os.environ.get("CI_REGISTRY_PASSWORD")
        if user and pwd:
            return {"username": user, "password": pwd}
        return None

    def publish(self, ctx: BuildContext) -> None:
        reg = ctx.config.get("registry", {})
        if not reg.get("enabled", False):
            return

        refs: list[str] = ctx.artifacts.get("image_tags", [])
        if not refs or ctx.dry_run:
            return

        auth = self._auth(ctx)
        digests: list[str] = []

        try:
            client = docker.from_env()
            for ref in refs:
                repo, tag = ref.rsplit(
                    ":", 1) if ":" in ref else (ref, "latest")
                push_kwargs: dict[str, object] = {
                    "repository": repo,
                    "tag": tag,
                    "stream": True,
                    "decode": True,
                }
                if auth:
                    push_kwargs["auth_config"] = auth

                # type: ignore[arg-type]
                for event in client.images.push(**push_kwargs):
                    if isinstance(event, dict):
                        if "error" in event:
                            raise LifecycleError(
                                f"[{ctx.project_name}] Push error for '{ref}': {event['error']}"
                            )
                        aux = event.get("aux")
                        if isinstance(aux, dict) and "Digest" in aux:
                            digests.append(f"{repo}@{aux['Digest']}")

            ctx.artifacts["pinned_image_ref"] = digests[0] if digests else refs[0]
            if digests:
                ctx.artifacts["image_digest"] = digests[0]
        except (DockerException, APIError) as exc:
            raise LifecycleError(
                f"[{ctx.project_name}] Failed pushing image: {exc}"
            ) from exc
