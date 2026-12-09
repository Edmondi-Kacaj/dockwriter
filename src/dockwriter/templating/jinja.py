"""Jinja2 templates.

Properties are available as nested names (``{{ project.version }}``,
``{{ git.short_commit }}``, ``{{ images.api }}``) and as the flat ``props``
mapping (``{{ props["image.ref"] }}``). Extra filters: ``to_json``,
``b64encode``, ``b64decode``, ``quote``; extra function: ``env(name,
default)``. Plugins add filters with ``Plugin.template_filters``.
"""

from __future__ import annotations

import base64
import json
import os
import shlex
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import jinja2

from dockwriter.core.errors import ConfigError
from dockwriter.templating.base import TemplateEngine, display_path, unflatten

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


def _to_json(value: Any, indent: int | None = None) -> str:
    return json.dumps(value, indent=indent, sort_keys=indent is not None, default=str)


def _b64encode(value: Any) -> str:
    raw = value if isinstance(value, bytes) else str(value).encode()
    return base64.b64encode(raw).decode()


def _b64decode(value: str) -> str:
    return base64.b64decode(value).decode()


def _env(name: str, default: Any = None) -> Any:
    return os.environ.get(name, default)


def _template_line(exc: BaseException) -> int | None:
    """The template line of a render error (Jinja maps its frames to template lines)."""
    tb, line = exc.__traceback__, None
    while tb is not None:
        if tb.tb_frame.f_code.co_filename in (
            "<template>",
        ) or tb.tb_frame.f_code.co_filename.endswith((".j2", ".jinja", ".jinja2")):
            line = tb.tb_lineno
        tb = tb.tb_next
    return line


BUILTIN_FILTERS: dict[str, Callable[..., Any]] = {
    "to_json": _to_json,
    "b64encode": _b64encode,
    "b64decode": _b64decode,
    "quote": lambda value: shlex.quote(str(value)),
}


class JinjaEngine(TemplateEngine):
    """Jinja2: conditions, loops, includes, macros and filters.

    Strict by default: an unknown name is an error, not an empty string
    (set ``strict = false`` in ``[tool.dockwriter.templates]`` to relax).
    ``{% include %}`` and ``{% import %}`` look next to the template, then in
    the package, then at the workspace root, then in ``search_path``.
    """

    name = "jinja"
    suffixes = (".j2", ".jinja", ".jinja2")
    description = "Jinja2 templates"

    def environment(
        self, ctx: BuildContext, *, source: Path | None, strict: bool, search_path: list[Path]
    ) -> jinja2.Environment:
        dirs = [*([source.parent] if source else []), ctx.paths.root, ctx.paths.workspace_root]
        dirs += search_path
        env = jinja2.Environment(
            loader=jinja2.FileSystemLoader([str(d) for d in dict.fromkeys(dirs)]),
            undefined=jinja2.StrictUndefined if strict else jinja2.Undefined,
            keep_trailing_newline=True,
            autoescape=False,  # configs, not HTML
        )
        env.filters.update(BUILTIN_FILTERS)
        env.filters.update(ctx.registry.template_filters)
        env.globals["env"] = _env
        return env

    def _search_path(self, ctx: BuildContext) -> list[Path]:
        from dockwriter.providers.templates.provider import TemplatesConfig

        cfg = ctx.section("templates", TemplatesConfig)
        return [ctx.paths.source(p) for p in cfg.search_path]

    def _error(self, ctx: BuildContext, source: Path | None, exc: Exception) -> ConfigError:
        where = display_path(source, ctx) if source else "template"
        line = getattr(exc, "lineno", None) or _template_line(exc)
        name = getattr(exc, "filename", None) or getattr(exc, "name", None)
        if name and source and Path(str(name)).name != source.name:
            where = f"{where} (in {name})"
        if line:
            where = f"{where}, line {line}"
        return ConfigError(f"[{ctx.name}] {where}: {exc}")

    def check(self, text: str, ctx: BuildContext, *, source: Path | None = None) -> None:
        env = self.environment(ctx, source=source, strict=True, search_path=self._search_path(ctx))
        try:
            env.parse(text)
        except jinja2.TemplateSyntaxError as exc:
            raise self._error(ctx, source, exc) from exc

    def render(
        self,
        text: str,
        ctx: BuildContext,
        *,
        source: Path | None = None,
        extra: Mapping[str, Any] | None = None,
        strict: bool | None = None,
    ) -> str:
        env = self.environment(
            ctx,
            source=source,
            strict=True if strict is None else strict,
            search_path=self._search_path(ctx),
        )
        flat = {**dict(ctx.properties), **dict(extra or {})}
        variables = {**unflatten(flat), "props": flat}
        try:
            return env.from_string(text).render(variables)
        except jinja2.TemplateError as exc:
            raise self._error(ctx, source, exc) from exc
