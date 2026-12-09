from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar

from dockwriter.hooks.decorators import HOOKS_ATTR

if TYPE_CHECKING:
    from dockwriter.cli.command import Command
    from dockwriter.info.base import InfoProvider
    from dockwriter.operations.base import Operation
    from dockwriter.providers.base import Provider
    from dockwriter.providers.docker.builders import ImageBuilder
    from dockwriter.providers.python.toolchains import Toolchain
    from dockwriter.registry import Registry
    from dockwriter.templating.base import TemplateEngine


class Plugin:
    """A named bundle of things dockwriter can use.

    Declare what the plugin adds as class attributes, and dockwriter registers
    them. Override ``register()`` for anything dynamic::

        class NotifyPlugin(Plugin):
            name = "notify"
            providers = (NotifyProvider,)
            hooks = (post_to_slack,)          # functions decorated with @after etc.

    Install it with an entry point in the ``dockwriter.plugins`` group, or list
    it in ``plugins = ["my_pkg.notify:NotifyPlugin"]``.
    """

    name: ClassVar[str]
    description: ClassVar[str] = ""
    providers: ClassVar[Sequence[Provider | type[Provider]]] = ()
    operations: ClassVar[Mapping[str, type[Operation]]] = {}
    info: ClassVar[Sequence[InfoProvider | type[InfoProvider]]] = ()
    hooks: ClassVar[Sequence[Callable[..., Any]]] = ()
    template_engines: ClassVar[Sequence[TemplateEngine | type[TemplateEngine]]] = ()
    template_filters: ClassVar[Mapping[str, Callable[..., Any]]] = {}
    """Jinja filters: ``{"slug": slugify}`` -> ``{{ name | slug }}``."""
    image_builders: ClassVar[Sequence[ImageBuilder | type[ImageBuilder]]] = ()
    toolchains: ClassVar[Sequence[Toolchain | type[Toolchain]]] = ()
    commands: ClassVar[Sequence[Command | type[Command]]] = ()
    """CLI subcommands. Only installed plugins can add commands (local
    plugins load after the command line is parsed)."""

    def register(self, registry: Registry) -> None:
        """Add this plugin's providers, operations, info providers and hooks."""
        for provider in self.providers:
            registry.register_provider(provider)
        for op_type, op_cls in self.operations.items():
            registry.register_operation(op_type, op_cls)
        for info in self.info:
            registry.register_info(info)
        for engine in self.template_engines:
            registry.register_template_engine(engine)
        for filter_name, func in self.template_filters.items():
            registry.register_template_filter(filter_name, func)
        for builder in self.image_builders:
            registry.register_image_builder(builder)
        for toolchain in self.toolchains:
            registry.register_toolchain(toolchain)
        for command in self.commands:
            registry.register_command(command)
        for func in self.hooks:
            for hook in getattr(func, HOOKS_ATTR, []):
                registry.add_hook(hook)


@dataclass
class PluginRecord:
    """What one loaded plugin added, for ``dockwriter plugins`` and error messages."""

    name: str
    source: str
    """Where it came from: ``built-in``, ``<dist> <version>``, a file path or a module."""
    description: str = ""
    providers: list[str] = field(default_factory=list)
    operations: list[str] = field(default_factory=list)
    info: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    templates: list[str] = field(default_factory=list)
    """Template engines, and ``filter:<name>`` for template filters."""
    image_builders: list[str] = field(default_factory=list)
    toolchains: list[str] = field(default_factory=list)
    hooks: int = 0

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    def describe(self) -> str:
        lines = [f"{self.name}  ({self.source})"]
        if self.description:
            lines.append(f"    {self.description}")
        for label, items in (
            ("providers", self.providers),
            ("operations", self.operations),
            ("info", self.info),
            ("commands", self.commands),
            ("templates", self.templates),
            ("image builders", self.image_builders),
            ("toolchains", self.toolchains),
        ):
            if items:
                lines.append(f"    {label}: {', '.join(items)}")
        if self.hooks:
            lines.append(f"    hooks: {self.hooks}")
        return "\n".join(lines)
