from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from dockwriter.core.errors import ConfigError
from dockwriter.templating.base import TemplateEngine, display_path

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class SimpleEngine(TemplateEngine):
    """``${name}`` placeholders, nothing else. Shell and compose syntax such as
    ``${VAR:-default}`` is left alone, and ``$${name}`` gives a literal ``${name}``.
    Unknown names are kept as they are unless strict (``strict_props``)."""

    name = "simple"
    description = "${name} placeholders"

    def render(
        self,
        text: str,
        ctx: BuildContext,
        *,
        source: Path | None = None,
        extra: Mapping[str, Any] | None = None,
        strict: bool | None = None,
    ) -> str:
        if strict is None:
            strict = ctx.package.core.strict_props
        try:
            return ctx.properties.render(text, strict=strict, extra=dict(extra or {}))
        except KeyError as exc:
            where = f"{display_path(source, ctx)}: " if source else ""
            raise ConfigError(f"[{ctx.name}] {where}{exc.args[0]}") from exc
