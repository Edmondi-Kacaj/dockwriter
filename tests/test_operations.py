from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dockwriter.core.errors import ConfigError

from .helpers import APP, run

Write = Callable[[str, str], Path]


def _ops(write: Write, ops: str) -> None:
    write("pyproject.toml", APP + ops)


def test_copy_mkdir_move_remove(tmp_path: Path, write: Write) -> None:
    write("conf/app.yaml", "a: 1\n")
    _ops(
        write,
        """
[[tool.dockwriter.ops]]
type = "copy"
src = "conf/app.yaml"
dest = "etc/app.yaml"

[[tool.dockwriter.ops]]
type = "mkdir"
path = "logs/a"

[[tool.dockwriter.ops]]
type = "move"
src = "etc/app.yaml"
dest = "final/app.yaml"

[[tool.dockwriter.ops]]
type = "remove"
path = "logs"
""",
    )
    run(tmp_path, "render")
    target = tmp_path / "target"
    assert (target / "final/app.yaml").read_text() == "a: 1\n"
    assert not (target / "etc/app.yaml").exists()
    assert not (target / "logs").exists()


@pytest.mark.parametrize(
    "op",
    [
        'type = "copy"\nsrc = "conf/app.yaml"\ndest = "../../evil.yaml"',
        'type = "remove"\npath = ".."',
        'type = "remove"\npath = "/etc"',
        'type = "move"\nsrc = "../src/app.py"\ndest = "app.py"',
        'type = "mkdir"\npath = "../outside"',
    ],
)
def test_operations_cannot_escape_target(tmp_path: Path, write: Write, op: str) -> None:
    write("conf/app.yaml", "a: 1\n")
    source = write("src/app.py", "x\n")
    _ops(write, f"[[tool.dockwriter.ops]]\n{op}\n")
    with pytest.raises(ConfigError):
        run(tmp_path, "render")
    assert source.exists()


@pytest.mark.parametrize(
    "op", ['type = "copy"', 'type = "move"\nsrc = "a"', 'type = "remove"', 'type = "nope"']
)
def test_invalid_operations_fail_at_plan_time(tmp_path: Path, write: Write, op: str) -> None:
    _ops(write, f"[[tool.dockwriter.ops]]\n{op}\n")
    with pytest.raises(ConfigError):
        run(tmp_path, "validate")
