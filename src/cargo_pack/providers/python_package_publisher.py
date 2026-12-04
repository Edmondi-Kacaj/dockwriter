from __future__ import annotations

import os
import subprocess

from cargo_pack.context import BuildContext
from cargo_pack.exceptions import LifecycleError


class PythonPackagePublisher:
    name = "python-package-publisher"

    def build(self, ctx: BuildContext) -> None:
        py_cfg = ctx.config.get("python_package", {})
        if not py_cfg.get("enabled", False):
            return

        wheels_dir = ctx.resolve_target_path(py_cfg.get("out_dir", "wheels"))
        ctx.artifacts["wheels_dir"] = str(wheels_dir)
        if ctx.dry_run:
            return

        wheels_dir.mkdir(parents=True, exist_ok=True)
        res = subprocess.run(
            ["uv", "build", "--no-sources", "--out-dir", str(wheels_dir)],
            check=False, cwd=str(ctx.project_root),
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise LifecycleError(
                f"[{ctx.project_name}] uv build failed: {res.stderr.strip() or res.stdout.strip()}"
            )

    def publish(self, ctx: BuildContext) -> None:
        py_cfg = ctx.config.get("python_package", {})
        if not py_cfg.get("enabled", False) or not py_cfg.get("publish", False):
            return

        wheels_dir = ctx.resolve_target_path(py_cfg.get("out_dir", "wheels"))
        if ctx.dry_run or not wheels_dir.exists():
            return

        env = os.environ.copy()
        if "publish_url" in py_cfg:
            env["UV_PUBLISH_URL"] = str(py_cfg["publish_url"])
        if "username_env" in py_cfg and os.environ.get(py_cfg["username_env"]):
            env["UV_PUBLISH_USERNAME"] = os.environ[py_cfg["username_env"]]
        if "password_env" in py_cfg and os.environ.get(py_cfg["password_env"]):
            env["UV_PUBLISH_PASSWORD"] = os.environ[py_cfg["password_env"]]

        files = [str(p) for p in wheels_dir.iterdir() if p.is_file()]
        if not files:
            return

        res = subprocess.run(
            ["uv", "publish", *files],
            check=False, cwd=str(ctx.project_root),
            env=env,
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise LifecycleError(
                f"[{ctx.project_name}] uv publish failed: {res.stderr.strip() or res.stdout.strip()}"
            )
