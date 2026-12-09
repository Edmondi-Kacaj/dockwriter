from __future__ import annotations

import base64
from collections.abc import Callable
from pathlib import Path

import pytest

from dockwriter import Engine, RunOptions
from dockwriter.core.errors import ConfigError
from dockwriter.templating import unflatten

from .conftest import FakeDocker
from .helpers import APP, DOCKER_APP, run

Write = Callable[[str, str], Path]


def _templates(write: Write, entries: str, base: str = APP) -> None:
    write("pyproject.toml", base + "[tool.dockwriter.templates]\n" + entries)


def _out(tmp_path: Path, rel: str) -> str:
    return (tmp_path / "target" / rel).read_text()


COMPOSE_J2 = """\
services:
{% for name in ["api", "worker"] %}
  {{ name }}:
    image: {{ props["image.ref"] }}
    environment:
      VERSION: "{{ project.version }}"
      COMMIT: "{{ git.commit }}"
      PORT: ${PORT:-8000}
{% endfor %}
{% if env("FEATURE_X") %}  x: true
{% endif %}"""


def test_jinja_by_suffix(
    tmp_path: Path, write: Write, fake_docker: FakeDocker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FEATURE_X", "1")
    _templates(write, '"compose.yaml.j2" = "compose.yaml"\n', base=DOCKER_APP)
    write("Dockerfile", "FROM scratch\n")
    write("compose.yaml.j2", COMPOSE_J2)
    run(tmp_path, "render", properties={"git.commit": "abc"})
    out = _out(tmp_path, "compose.yaml")
    assert out.count("image: ghcr.io/acme/app:1.2.0") == 2
    assert 'COMMIT: "abc"' in out and 'VERSION: "1.2.0"' in out
    assert "PORT: ${PORT:-8000}" in out  # compose syntax untouched
    assert out.endswith("  x: true\n")


def test_unknown_name_fails_with_file_and_line(tmp_path: Path, write: Write) -> None:
    _templates(write, '"a.txt.j2" = "a.txt"\n')
    write("a.txt.j2", "ok\nversion {{ project.verison }}\n")
    with pytest.raises(ConfigError, match=r"a\.txt\.j2, line 2: .*verison"):
        run(tmp_path, "render")


def test_not_strict_renders_empty(tmp_path: Path, write: Write) -> None:
    _templates(write, 'strict = false\n"a.txt.j2" = "a.txt"\n')
    write("a.txt.j2", "[{{ nope }}]\n")
    run(tmp_path, "render")
    assert _out(tmp_path, "a.txt") == "[]\n"


def test_syntax_error_caught_at_plan_time(tmp_path: Path, write: Write) -> None:
    _templates(write, '"a.txt.j2" = "a.txt"\n')
    write("a.txt.j2", "line one\n{% if x %}\nno endif\n")
    with pytest.raises(ConfigError, match=r"a\.txt\.j2, line \d+"):
        Engine().plan(tmp_path, RunOptions(phases=["validate"]))


def test_includes_and_search_path(tmp_path: Path, write: Write) -> None:
    _templates(write, 'search_path = ["shared"]\n"conf/app.ini.j2" = "app.ini"\n')
    write("conf/_header.j2", "# {{ project.name }}\n")
    write("shared/macros.j2", "{% macro kv(k, v) %}{{ k }}={{ v }}{% endmacro %}")
    write(
        "conf/app.ini.j2",
        '{% include "_header.j2" %}{% from "macros.j2" import kv %}'
        '{{ kv("v", project.version) }}\n',
    )
    run(tmp_path, "render")
    assert _out(tmp_path, "app.ini") == "# app\nv=1.2.0\n"


def test_folder_rendering(tmp_path: Path, write: Write) -> None:
    _templates(write, '"deploy/" = "k8s/"\n')
    write("deploy/values.yaml.j2", "tag: {{ project.version }}\n")
    write("deploy/notes.txt", "version ${project.version}\n")
    write("deploy/sub/x.yaml", "name: ${project.name}\n")
    (tmp_path / "deploy/logo.png").write_bytes(b"\x89PNG\x00\xff")
    run(tmp_path, "render")
    assert _out(tmp_path, "k8s/values.yaml") == "tag: 1.2.0\n"
    assert _out(tmp_path, "k8s/notes.txt") == "version 1.2.0\n"
    assert _out(tmp_path, "k8s/sub/x.yaml") == "name: app\n"
    assert (tmp_path / "target/k8s/logo.png").read_bytes() == b"\x89PNG\x00\xff"


def test_engine_choice(tmp_path: Path, write: Write) -> None:
    _templates(
        write,
        'engine = "jinja"\n"a.txt" = "a.txt"\n"b.txt" = { dest = "b.txt", engine = "simple" }\n',
    )
    write("a.txt", "{{ project.name }}\n")
    write("b.txt", "${project.name} {{ untouched }}\n")
    run(tmp_path, "render")
    assert _out(tmp_path, "a.txt") == "app\n"
    assert _out(tmp_path, "b.txt") == "app {{ untouched }}\n"


def test_unknown_engine(tmp_path: Path, write: Write) -> None:
    _templates(write, '"a.txt" = { dest = "a.txt", engine = "mustache" }\n')
    write("a.txt", "x\n")
    with pytest.raises(ConfigError, match="Unknown template engine 'mustache'"):
        run(tmp_path, "validate")


def test_builtin_filters(tmp_path: Path, write: Write) -> None:
    _templates(write, '"a.txt.j2" = "a.txt"\n')
    write(
        "a.txt.j2",
        '{{ {"v": project.version} | to_json }}\n{{ "hi" | b64encode }}\n{{ "it\'s" | quote }}\n',
    )
    run(tmp_path, "render")
    lines = _out(tmp_path, "a.txt").splitlines()
    assert lines == ['{"v": "1.2.0"}', base64.b64encode(b"hi").decode(), "'it'\"'\"'s'"]


PLUGIN = """
from dockwriter import Plugin
from dockwriter.templating import TemplateEngine

class UpperEngine(TemplateEngine):
    name = "upper"
    suffixes = (".up",)

    def render(self, text, ctx, *, source=None, extra=None, strict=None):
        return text.upper()

class TextPlugin(Plugin):
    name = "text"
    template_engines = (UpperEngine,)
    template_filters = {"shout": lambda v: str(v).upper() + "!"}
"""


def test_plugins_add_engines_and_filters(tmp_path: Path, write: Write) -> None:
    write(
        "pyproject.toml",
        APP + 'plugins = ["text.py"]\n[tool.dockwriter.templates]\n'
        '"a.txt.j2" = "a.txt"\n"b.txt.up" = "b.txt"\n',
    )
    write("text.py", PLUGIN)
    write("a.txt.j2", "{{ project.name | shout }}\n")
    write("b.txt.up", "hello\n")
    run(tmp_path, "render")
    assert _out(tmp_path, "a.txt") == "APP!\n"
    assert _out(tmp_path, "b.txt") == "HELLO\n"


def test_templated_dockerfile_is_built(
    tmp_path: Path, write: Write, fake_docker: FakeDocker
) -> None:
    base = DOCKER_APP.replace(
        "[tool.dockwriter.registry]",
        'dockerfile = "target/docker/Dockerfile"\n[tool.dockwriter.registry]',
    )
    _templates(write, '"docker/" = "docker/"\n', base=base)
    write("docker/Dockerfile.j2", "FROM python:3.13\nLABEL version={{ project.version }}\n")
    run(tmp_path, "build")
    assert _out(tmp_path, "docker/Dockerfile").endswith("version=1.2.0\n")
    dockerfile = Path(fake_docker.images.build_calls[0]["dockerfile"])
    assert dockerfile.as_posix().endswith("target/docker/Dockerfile")


def test_rendering_keeps_the_template_line_endings(tmp_path: Path, write: Write) -> None:
    _templates(write, '"lf.txt" = "lf.txt"\n"crlf.txt" = "crlf.txt"\n')
    (tmp_path / "lf.txt").write_bytes(b"version ${project.version}\n")
    (tmp_path / "crlf.txt").write_bytes(b"version ${project.version}\r\n")
    run(tmp_path, "render")
    assert (tmp_path / "target/lf.txt").read_bytes() == b"version 1.2.0\n"
    assert (tmp_path / "target/crlf.txt").read_bytes() == b"version 1.2.0\r\n"


def test_unflatten() -> None:
    assert unflatten({"git.commit": "abc", "a": 1, "a.b": 2, "x.y.z": 3}) == {
        "git": {"commit": "abc"},
        "a": 1,
        "x": {"y": {"z": 3}},
    }
