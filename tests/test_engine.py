from __future__ import annotations

import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from dockwriter import Engine, Phase, Provider, RunOptions, Step
from dockwriter.core.artifacts import Bundle, DockerImage
from dockwriter.core.errors import ConfigError, PlanError
from dockwriter.registry import Registry

from .conftest import FakeDocker
from .helpers import APP, DOCKER_APP, run

Write = Callable[[str, str], Path]


def _plan(tmp_path: Path, *phases: str, **options: object) -> str:
    plans = Engine().plan(tmp_path, RunOptions(phases=list(phases), **options))  # type: ignore[arg-type]
    return "\n".join(p.describe() for p in plans)


def test_plan_lists_enabled_steps_in_order(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", DOCKER_APP + "enabled = true\n")
    write("Dockerfile", "FROM scratch\n")
    out = _plan(tmp_path, "publish")
    assert out.splitlines() == [
        "app",
        "  validate",
        "    + core.check-config",
        "    + docker.tags",
        "  render",
        "    (nothing to do)",
        "  build",
        "    + docker.build",
        "  package",
        "    (nothing to do)",
        "  publish",
        "    + registry.push",
    ]


def test_publish_only_without_build_fails_at_plan_time(
    tmp_path: Path, write: Write, fake_docker: FakeDocker
) -> None:
    write("pyproject.toml", DOCKER_APP + "enabled = true\n")
    write("Dockerfile", "FROM scratch\n")
    with pytest.raises(PlanError, match=r"registry.push.*docker.build.*build phase"):
        run(tmp_path, "publish", only=True)
    assert fake_docker.images.push_calls == []


def test_registry_without_docker_fails_at_plan_time(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + "[tool.dockwriter.registry]\nenabled = true\n")
    with pytest.raises(PlanError, match="docker-image"):
        run(tmp_path, "publish")


def test_skip_removes_steps_and_is_shown_in_plan(
    tmp_path: Path, write: Write, fake_docker: FakeDocker
) -> None:
    write("pyproject.toml", DOCKER_APP)
    write("Dockerfile", "FROM scratch\n")
    assert "- docker.build  (skipped: skip)" in _plan(tmp_path, "build", skip=["docker.*"])
    run(tmp_path, "build", skip=["docker.build"])
    assert fake_docker.images.build_calls == []


def test_unknown_config_section_is_an_error(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + "[tool.dockwriter.dokcer]\nenabled = true\n")
    with pytest.raises(ConfigError, match="dokcer"):
        run(tmp_path, "validate")


def test_unknown_key_inside_section_is_an_error(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + "[tool.dockwriter.docker]\nenabeld = true\n")
    with pytest.raises(ConfigError, match="enabeld"):
        run(tmp_path, "validate")


def test_clean_keeps_sources(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP)
    source = write("src/app.py", "x = 1\n")
    write("target/old.txt", "old\n")
    run(tmp_path, "validate")
    assert source.exists()
    assert not (tmp_path / "target/old.txt").exists()


def test_docker_build_uses_root_dockerfile_and_tags(
    tmp_path: Path, write: Write, fake_docker: FakeDocker
) -> None:
    write("pyproject.toml", DOCKER_APP)
    write("Dockerfile", "FROM scratch\n")
    result = run(tmp_path, "build")
    call = fake_docker.images.build_calls[0]
    assert call["dockerfile"] == str(tmp_path / "Dockerfile")
    assert call["tag"] == "ghcr.io/acme/app:1.2.0"
    assert fake_docker.images.image.extra_tags == [("ghcr.io/acme/app", "latest")]
    image = result.packages["app"].context.artifacts.require(DockerImage)
    assert image.image_id == "sha256:imageid"


def test_missing_dockerfile_fails_at_plan_time(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", DOCKER_APP)
    with pytest.raises(ConfigError, match="No Dockerfile"):
        run(tmp_path, "validate")


def test_templates_see_own_image_ref_and_keep_compose_syntax(
    tmp_path: Path, write: Write, fake_docker: FakeDocker
) -> None:
    write(
        "pyproject.toml",
        DOCKER_APP + '[tool.dockwriter.templates]\n"compose.tpl.yaml" = "compose.yaml"\n',
    )
    write("Dockerfile", "FROM scratch\n")
    write("compose.tpl.yaml", "image: ${image.ref}\nport: ${PORT:-8000}\nsha: ${git.commit}\n")
    run(tmp_path, "render", properties={"git.commit": "abc"})
    out = (tmp_path / "target/compose.yaml").read_text()
    assert out == "image: ghcr.io/acme/app:1.2.0\nport: ${PORT:-8000}\nsha: abc\n"


def test_publish_pushes_and_pins_the_release_zip(
    tmp_path: Path, write: Write, fake_docker: FakeDocker
) -> None:
    write(
        "pyproject.toml",
        DOCKER_APP
        + "enabled = true\n"
        + '[tool.dockwriter.templates]\n"compose.tpl.yaml" = "compose.yaml"\n'
        + "[tool.dockwriter.package.zip]\nenabled = true\npin_image_ref = true\n",
    )
    write("Dockerfile", "FROM scratch\n")
    write("compose.tpl.yaml", "image: ${image.ref}\n")
    result = run(tmp_path, "publish")

    assert [c["tag"] for c in fake_docker.images.push_calls] == ["1.2.0", "latest"]
    ctx = result.packages["app"].context
    assert ctx.artifacts.require(DockerImage).digest == "ghcr.io/acme/app@sha256:abc123"
    assert ctx.properties["image.digest"] == "ghcr.io/acme/app@sha256:abc123"
    with zipfile.ZipFile(ctx.artifacts.require(Bundle).path) as zf:
        assert zf.read("compose.yaml").decode() == "image: ghcr.io/acme/app@sha256:abc123\n"


def test_later_packages_see_earlier_images(
    tmp_path: Path, write: Write, fake_docker: FakeDocker
) -> None:
    write(
        "pyproject.toml",
        '[project]\nname = "root"\nversion = "1"\n[tool.uv.workspace]\nmembers = ["svc/*"]\n',
    )
    write(
        "svc/my-api/pyproject.toml",
        '[project]\nname = "my-api"\nversion = "1.0"\n[tool.dockwriter.docker]\nenabled = true\n',
    )
    write("svc/my-api/Dockerfile", "FROM scratch\n")
    write(
        "svc/web/pyproject.toml",
        '[project]\nname = "web"\nversion = "1.0"\n[tool.dockwriter]\ndepends_on = ["my-api"]\n'
        '[tool.dockwriter.templates]\n"c.tpl" = "c.txt"\n',
    )
    write("svc/web/c.tpl", "api=${images.my_api}\n")
    run(tmp_path, "build", packages=["web", "my-api"])
    assert (tmp_path / "svc/web/target/c.txt").read_text() == "api=my-api:1.0\n"


def test_property_precedence(tmp_path: Path, write: Write, monkeypatch: pytest.MonkeyPatch) -> None:
    write(
        "pyproject.toml",
        APP + '[tool.dockwriter.properties]\na = "config"\nb = "config"\nc = "config"\n',
    )
    monkeypatch.setenv("DOCKWRITER_VAR_B", "env")
    monkeypatch.setenv("DOCKWRITER_VAR_C", "env")
    ctx = run(tmp_path, "validate", properties={"c": "cli"}).packages["app"].context
    assert (ctx.properties["a"], ctx.properties["b"], ctx.properties["c"]) == (
        "config",
        "env",
        "cli",
    )
    assert ctx.properties["project.version"] == "1.2.0"
    explained = ctx.properties.explain("c")
    assert explained is not None and explained.source == "cli"


def test_custom_provider_plugs_in_without_core_changes(tmp_path: Path, write: Write) -> None:
    """A provider with its own config section, step and artifact requirement."""
    from dockwriter.config.schema import SectionModel
    from dockwriter.providers.base import ConfiguredProvider

    class NotifyConfig(SectionModel):
        channel: str = "#builds"

    seen: list[str] = []

    class NotifyStep(Step):
        name = "notify.send"
        phase = Phase.PACKAGE
        provider: NotifyProvider

        def run(self, ctx):  # type: ignore[no-untyped-def]
            seen.append(f"{self.provider.config(ctx).channel}:{ctx.properties['project.name']}")

    class NotifyProvider(ConfiguredProvider[NotifyConfig]):
        name = "notify"
        config_key = "notify"
        config_model = NotifyConfig

        def steps(self, ctx):  # type: ignore[no-untyped-def]
            return [NotifyStep(self)]

    write("pyproject.toml", APP + '[tool.dockwriter.notify]\nchannel = "#releases"\n')
    registry = Registry.with_plugins()
    registry.register_provider(NotifyProvider)
    assert isinstance(registry.providers["notify"], Provider)
    Engine(registry).run(tmp_path, RunOptions(phases=["package"]))
    assert seen == ["#releases:app"]
