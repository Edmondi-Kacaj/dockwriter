"""Template engines. Each one is an object registered by a plugin; the
built-ins are ``simple`` (``${name}``) and ``jinja`` (Jinja2)."""

from dockwriter.templating.base import TemplateEngine, unflatten
from dockwriter.templating.jinja import JinjaEngine
from dockwriter.templating.simple import SimpleEngine

__all__ = ["JinjaEngine", "SimpleEngine", "TemplateEngine", "unflatten"]
