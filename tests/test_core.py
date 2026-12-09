from __future__ import annotations

from pathlib import Path

import pytest

from dockwriter.core.artifacts import ArtifactStore, DockerImage
from dockwriter.core.errors import ConfigError, LifecycleError
from dockwriter.core.paths import BuildPaths
from dockwriter.core.phases import Phase
from dockwriter.core.properties import PropertySet, render_text
from dockwriter.info import GitInfo, GitInfoProvider, InfoBag
from dockwriter.workspace import Package

P = Phase


def test_phase_select_runs_earlier_phases() -> None:
    assert Phase.select(["publish"]) == list(Phase)
    assert Phase.select(["render"]) == [P.VALIDATE, P.RENDER]
    assert Phase.select(["publish", "validate"], only=True) == [P.VALIDATE, P.PUBLISH]
    assert Phase.select([]) == list(Phase)
    with pytest.raises(ConfigError, match="Unknown phase"):
        Phase.select(["deploy"])


@pytest.mark.parametrize("text", ["${A:-x}", "${A-x}", "${A:?e}", "$PATH", "${A:+x}"])
def test_shell_syntax_untouched_in_strict_mode(text: str) -> None:
    assert render_text(text, {}, strict=True) == text


def test_render_escape_and_strict() -> None:
    assert render_text("$${a} ${a}", {"a": 1}) == "${a} 1"
    assert render_text("${missing}", {}) == "${missing}"
    with pytest.raises(KeyError):
        render_text("${missing}", {}, strict=True)


def test_property_layers_and_explain() -> None:
    props = PropertySet()
    props.add_layer("config", {"a": "config", "nested": {"b": 1}})
    props.add_layer("cli", {"a": "cli"})
    assert props["a"] == "cli"
    assert props["nested.b"] == 1
    explained = props.explain("a")
    assert explained is not None and explained.source == "cli"


@pytest.mark.parametrize("target", [".", "..", "../x", "/tmp"])
def test_build_paths_reject_unsafe_target(tmp_path: Path, target: str) -> None:
    with pytest.raises(ConfigError, match="target_dir"):
        BuildPaths.create(tmp_path, tmp_path, target, "target/dist")


def test_in_target_refuses_escape(tmp_path: Path) -> None:
    paths = BuildPaths.create(tmp_path, tmp_path, "target", "target/dist")
    with pytest.raises(ConfigError):
        paths.in_target("../../etc")


def test_artifact_store() -> None:
    store = ArtifactStore()
    assert store.get(DockerImage) is None
    with pytest.raises(LifecycleError):
        store.require(DockerImage)
    store.put(DockerImage(tags=["a:1", "a:latest"]))
    image = store.require(DockerImage)
    assert image.ref == "a:1" and image.pinned_ref == "a:1"
    image.digest = "a@sha256:x"
    assert image.pinned_ref == "a@sha256:x"


def test_info_fields_become_properties() -> None:
    info = GitInfo(branch="main", commit="abcdef123", short_commit="abcdef1", tag="v1", dirty=True)
    assert info.to_properties() == {
        "git.branch": "main",
        "git.commit": "abcdef123",
        "git.short_commit": "abcdef1",
        "git.tag": "v1",
        "git.dirty": True,
    }
    bag = InfoBag([info])
    assert bag.get(GitInfo).branch == "main"
    assert bag["git"] is info


def test_git_info_without_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    pkg = Package.create("app", "1", tmp_path, {})
    assert GitInfoProvider().collect(pkg) == GitInfo()
