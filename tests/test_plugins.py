from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from dockwriter import Engine, Plugin, RunOptions
from dockwriter.core.artifacts import DockerImage
from dockwriter.core.errors import ConfigError
from dockwriter.providers.core import CoreProvider
from dockwriter.registry import Registry

from .conftest import FakeDocker
from .helpers import APP, DOCKER_APP, run

Write = Callable[[str, str], Path]

BUILTIN = {"bundle", "cli", "compose", "core", "docker", "files", "info", "python", "shell"}

# A local plugin file: a provider with one step that writes a marker file.
MARKER_PLUGIN = """
from dockwriter import Phase, Plugin, Provider, Step

class MarkerStep(Step):
    name = "marker.write"
    phase = Phase.RENDER

    def run(self, ctx):
        (ctx.paths.target / "marker.txt").write_text(ctx.name)

class MarkerProvider(Provider):
    name = "marker"

    def steps(self, ctx):
        return [MarkerStep(self)]

class MarkerPlugin(Plugin):
    name = "marker"
    description = "Writes a marker"
    providers = (MarkerProvider,)
"""

# Replaces docker.build with a fake that still produces the image.
FAKE_BUILD_PLUGIN = """
from dockwriter import DockerImage, Phase, Plugin, Provider, Step

class FakeBuild(Step):
    name = "docker.build"
    override = True
    phase = Phase.BUILD
    produces = (DockerImage,)

    def run(self, ctx):
        ref = ctx.properties["image.ref"]
        ctx.artifacts.put(DockerImage(tags=[ref], image_id="sha256:fake"))

class FakeBuildProvider(Provider):
    name = "fake-build"

    def steps(self, ctx):
        return [FakeBuild(self)]

class FakeBuildPlugin(Plugin):
    name = "fake-build"
    providers = (FakeBuildProvider,)
"""


def _two_packages(write: Write, root_extra: str = "") -> None:
    write(
        "pyproject.toml",
        '[project]\nname = "root"\nversion = "1"\n'
        '[tool.uv.workspace]\nmembers = ["svc/*"]\n' + root_extra,
    )
    for name in ("api", "worker"):
        write(
            f"svc/{name}/pyproject.toml",
            f'[project]\nname = "{name}"\nversion = "1"\n[tool.dockwriter]\n',
        )


def test_builtins_are_plugins_loaded_from_entry_points() -> None:
    registry = Registry.with_plugins()
    assert set(registry.plugins) == BUILTIN
    docker = registry.plugins["docker"]
    assert docker.source == "built-in"
    assert docker.providers == ["docker", "registry"]
    assert registry.plugins["files"].operations == ["copy", "mkdir", "move", "remove"]


def test_package_plugin_applies_to_that_package_only(tmp_path: Path, write: Write) -> None:
    _two_packages(write)
    write(
        "svc/api/pyproject.toml",
        '[project]\nname = "api"\nversion = "1"\n'
        '[tool.dockwriter]\nplugins = ["build/marker.py"]\n',
    )
    write("svc/api/build/marker.py", MARKER_PLUGIN)
    run(tmp_path, "render", all_packages=True)
    assert (tmp_path / "svc/api/target/marker.txt").read_text() == "api"
    assert not (tmp_path / "svc/worker/target/marker.txt").exists()


def test_workspace_plugin_applies_to_every_package(tmp_path: Path, write: Write) -> None:
    _two_packages(write, '[tool.dockwriter.workspace]\nplugins = ["tools/"]\n')
    write("tools/marker.py", MARKER_PLUGIN)
    write("tools/_helper.py", "raise RuntimeError('files starting with _ are not loaded')\n")
    result = run(tmp_path, "render", all_packages=True)
    assert set(result.packages) == {"api", "worker"}  # root has only workspace config
    for name in ("api", "worker"):
        assert (tmp_path / f"svc/{name}/target/marker.txt").read_text() == name


def test_plugin_from_an_importable_module(
    tmp_path: Path, write: Write, monkeypatch: pytest.MonkeyPatch
) -> None:
    write("libs/acme_marker.py", MARKER_PLUGIN)
    monkeypatch.syspath_prepend(str(tmp_path / "libs"))
    monkeypatch.delitem(sys.modules, "acme_marker", raising=False)
    write("pyproject.toml", APP + 'plugins = ["acme_marker:MarkerPlugin"]\n')
    engine = Engine()
    engine.run(tmp_path, RunOptions(phases=["render"]))
    assert (tmp_path / "target/marker.txt").read_text() == "app"
    assert engine.registry.plugins["marker"].source == "acme_marker:MarkerPlugin"


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ("build/missing.py", "not found"),
        ("no_such_module_xyz", "Can't import"),
        ("os:no_such_attr", "has no"),
    ],
)
def test_bad_plugin_specs(tmp_path: Path, write: Write, spec: str, message: str) -> None:
    write("pyproject.toml", APP + f'plugins = ["{spec}"]\n')
    with pytest.raises(ConfigError, match=message):
        run(tmp_path, "validate")


def test_plugin_name_clash_is_an_error() -> None:
    class Again(Plugin):
        name = "docker"

    with pytest.raises(ConfigError, match="clashes"):
        Registry.with_plugins().load_plugin(Again, name="docker", source="test")


def test_duplicate_provider_needs_replace() -> None:
    registry = Registry.with_plugins()
    with pytest.raises(ConfigError, match="already registered"):
        registry.register_provider(CoreProvider)
    registry.register_provider(CoreProvider, replace=True)


def test_register_function_plugin(tmp_path: Path, write: Write) -> None:
    write("pyproject.toml", APP + 'plugins = ["build/ops.py"]\n')
    write(
        "build/ops.py",
        """
from dockwriter.operations import CopyOperation

class Touch(CopyOperation):
    pass

def register(registry):
    registry.register_operation("touch", Touch)
""",
    )
    engine = Engine()
    ws = engine.load_workspace(tmp_path, RunOptions())
    registry = engine.package_registry(ws.packages["app"], ws)
    assert "touch" in registry.operations
    assert registry.plugins["build/ops.py"].operations == ["touch"]


def test_step_override_keeps_name_hooks_and_dependants(
    tmp_path: Path, write: Write, fake_docker: FakeDocker
) -> None:
    write("pyproject.toml", DOCKER_APP + 'enabled = true\n[tool.dockwriter]\nplugins = ["p.py"]\n')
    write("Dockerfile", "FROM scratch\n")
    write("p.py", FAKE_BUILD_PLUGIN)
    write(
        "dockwriter_hooks.py",
        """
from dockwriter.hooks import after

@after(step="docker.build")
def seen(event):
    (event.ctx.paths.target / "hook.txt").write_text(event.step.provider.name)
""",
    )
    plans = Engine().plan(tmp_path, RunOptions(phases=["publish"]))
    assert "+ docker.build  (overridden by fake-build)" in plans[0].describe()

    result = run(tmp_path, "publish")
    assert fake_docker.images.build_calls == []  # the real build never ran
    assert [c["tag"] for c in fake_docker.images.push_calls] == ["1.2.0"]
    image = result.packages["app"].context.artifacts.require(DockerImage)
    assert image.image_id == "sha256:fake"
    assert (tmp_path / "target/hook.txt").read_text() == "fake-build"


def test_override_of_unknown_step_is_an_error(tmp_path: Path, write: Write) -> None:
    write(
        "pyproject.toml",
        APP + '[[tool.dockwriter.steps]]\nname = "nope.build"\noverride = true\n'
        'phase = "build"\nrun = "true"\n',
    )
    with pytest.raises(ConfigError, match=r"no step named 'nope\.build'"):
        run(tmp_path, "validate")


def test_same_name_without_override_is_an_error(tmp_path: Path, write: Write) -> None:
    write(
        "pyproject.toml",
        APP + '[[tool.dockwriter.steps]]\nname = "docker.build"\nphase = "build"\nrun = "true"\n',
    )
    with pytest.raises(ConfigError, match=r"Two steps are named 'docker\.build'"):
        run(tmp_path, "validate")
