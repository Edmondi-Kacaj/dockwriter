from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class TemplateEngine(ABC):
    """Turns template text into output text for one package.

    ``suffixes`` pick the engine automatically for files such as
    ``values.yaml.j2``; the suffix is dropped from the output name when a
    whole folder is rendered.
    """

    name: ClassVar[str]
    suffixes: ClassVar[tuple[str, ...]] = ()
    description: ClassVar[str] = ""

    @abstractmethod
    def render(
        self,
        text: str,
        ctx: BuildContext,
        *,
        source: Path | None = None,
        extra: Mapping[str, Any] | None = None,
        strict: bool | None = None,
    ) -> str:
        """Render ``text``.

        Args:
            source: The template file, for error messages and relative includes.
            extra: Values that override the package's properties.
            strict: Fail on unknown names. None: the engine's default.

        Raises:
            ConfigError: With the file and line, if the template is wrong.
        """

    def check(self, text: str, ctx: BuildContext, *, source: Path | None = None) -> None:  # noqa: B027
        """Check the template's syntax at plan time. Raise ``ConfigError``."""


def display_path(path: Path, ctx: BuildContext) -> str:
    """``path`` relative to the workspace root, for messages."""
    root = ctx.paths.workspace_root
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)


def unflatten(flat: Mapping[str, Any]) -> dict[str, Any]:
    """``{"git.commit": "abc"}`` -> ``{"git": {"commit": "abc"}}``.

    When a name is both a value and a prefix (``a`` and ``a.b``), the value
    wins; the longer name stays available through ``props["a.b"]``.
    """
    root: dict[str, Any] = {}
    for key in sorted(flat, key=lambda k: (k.count("."), k)):
        parts = key.split(".")
        node = root
        for part in parts[:-1]:
            child = node.setdefault(part, {})
            if not isinstance(child, dict):
                break
            node = child
        else:
            node.setdefault(parts[-1], flat[key])
    return root
