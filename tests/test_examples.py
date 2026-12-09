"""The example projects stay valid: they plan, and their compose files render."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from dockwriter import Engine, RunOptions
from dockwriter.providers.python import Toolchain

EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.fixture
def example(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(Toolchain, "available", lambda self: True)
    monkeypatch.setattr("dockwriter.core.process.run_process", lambda argv, **kw: 0)

    def copy(name: str) -> Path:
        dest = tmp_path / name
        shutil.copytree(EXAMPLES / name, dest)
        return dest

    return copy


def test_single_app(example) -> None:  # type: ignore[no-untyped-def]
    root = example("single-app")
    plans = Engine().plan(root, RunOptions(phases=["build"]))
    steps = {s.name for p in plans for phase in p.phases for s in p.steps_to_run(phase)}
    assert {"python.lint", "python.test", "docker.build", "compose.render"} <= steps

    Engine().run(root, RunOptions(phases=["render"]))
    compose = yaml.safe_load((root / "target/compose.yaml").read_text())
    assert compose["services"]["hello"]["image"] == "ghcr.io/your-org/hello:0.1.0"


def test_uv_monorepo(example) -> None:  # type: ignore[no-untyped-def]
    root = example("uv-monorepo")
    result = Engine().run(root, RunOptions(phases=["render"], all_packages=True))
    assert list(result.packages) == ["api", "worker", "deploy"]
    compose = yaml.safe_load((root / "deploy/target/compose.yaml").read_text())
    # The registry comes from a workspace property: ${registry}.
    assert compose["services"]["api"]["image"] == "ghcr.io/your-org/api:1.0.0"
    assert compose["services"]["worker"]["depends_on"] == ["api"]
    assert set(compose["services"]) == {"api", "worker", "redis"}


def _steps(root: Path, *phases: str, **options: object) -> dict[str, set[str]]:
    plans = Engine().plan(root, RunOptions(phases=list(phases), **options))  # type: ignore[arg-type]
    return {p.package: {s.name for ph in p.phases for s in p.steps_to_run(ph)} for p in plans}


def test_poetry_lib(example) -> None:  # type: ignore[no-untyped-def]
    root = example("poetry-lib")
    steps = _steps(root, "publish")["acme-invoices"]
    assert {"python.lint", "python.typecheck", "python.test", "python.publish"} <= steps
    assert not any(s.startswith("docker.") for s in steps)


def test_pip_app(example, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    from dockwriter.providers.docker.bake import Buildx

    # Two platforms need docker buildx (the tests turn it off by default).
    monkeypatch.setattr(Buildx, "available", staticmethod(lambda docker="docker": True))
    root = example("pip-app")
    steps = _steps(root, "build")["status-page"]
    assert {"python.test", "docker.build"} <= steps
    assert "python.lint" not in steps


def test_full_stack(example) -> None:  # type: ignore[no-untyped-def]
    root = example("full-stack")
    steps = _steps(root, "publish", all_packages=True)
    assert list(steps) == ["shop-core", "shop-api", "shop-worker", "web", "deploy"]
    assert "web.test" in steps["web"]
    assert {"compose.render", "compose.pin", "bundle.zip"} <= steps["deploy"]

    Engine().run(root, RunOptions(phases=["render"], all_packages=True, profiles=["prod"]))
    compose = yaml.safe_load((root / "deploy/target/compose.yaml").read_text())
    services = compose["services"]
    assert compose["name"] == "shop-prod"
    assert services["db"]["image"] == "postgres:17.2"
    assert services["redis"]["image"] == "redis:8-alpine"
    assert services["worker"]["deploy"] == {"replicas": 3}
    assert services["api"]["image"] == "ghcr.io/your-org/shop/api:1.4.0"
    assert (root / "web/target/nginx.conf").read_text().count("server_name shop.example;") == 1
    assert "APP_ENV=prod" in (root / "deploy/target/.env").read_text()
    assert (root / "deploy/target/db/init.sql").is_file()
    assert '"profiles": "prod"' in (root / "deploy/target/release.json").read_text()


def test_custom_plugins(example) -> None:  # type: ignore[no-untyped-def]
    root = example("custom-plugins")
    steps = _steps(root, "package")["greeter-service"]
    assert {"acme.version-file", "acme.checksums", "compile", "python.lint"} <= steps

    Engine().run(root, RunOptions(phases=["package"]))
    target = root / "target"
    assert '"version": "0.5.0"' in (target / "version.json").read_text()
    assert (target / "BUILD_INFO").read_text().startswith("greeter-service 0.5.0 (")
    assert "greeter-service-0-5-0" in (target / "RELEASE.md").read_text()
    assert "greeter-service-0.5.0-release.zip" in (target / "dist/SHA256SUMS").read_text()


def test_custom_plugins_changelog_hook(example) -> None:  # type: ignore[no-untyped-def]
    from dockwriter import DockwriterError

    root = example("custom-plugins")
    (root / "CHANGELOG.md").write_text("# Changelog\n")
    with pytest.raises(DockwriterError, match=r"## 0\.5\.0"):
        Engine().run(root, RunOptions(phases=["validate"]))


def test_registries(example) -> None:  # type: ignore[no-untyped-def]
    root = example("registries")
    steps = _steps(root, "publish", all_packages=True)
    assert {"python.build", "python.publish"} <= steps["acme-money"]
    assert "registry.push" in steps["acme-payments"]
    assert {"compose.pin", "bundle.pin"} <= steps["deploy"]

    Engine().run(root, RunOptions(phases=["render"], all_packages=True))
    compose = yaml.safe_load((root / "deploy/target/compose.yaml").read_text())
    assert set(compose["services"]) == {"payments", "notifier", "db"}
    assert compose["services"]["payments"]["image"] == "ghcr.io/your-org/acme/payments:3.0.2"
    assert "x-dockwriter-package" not in compose["services"]["notifier"]

    Engine().run(root, RunOptions(phases=["render"], all_packages=True, profiles=["gitlab"]))
    compose = yaml.safe_load((root / "deploy/target/compose.yaml").read_text())
    assert compose["services"]["notifier"]["image"] == (
        "registry.gitlab.com/your-group/acme/notifier:1.7.0"
    )
