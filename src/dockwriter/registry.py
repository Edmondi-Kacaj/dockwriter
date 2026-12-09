from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from dockwriter.core.errors import ConfigError
from dockwriter.hooks.hook import Hook
from dockwriter.hooks.manager import HookManager
from dockwriter.info.base import InfoProvider
from dockwriter.operations.base import Operation
from dockwriter.plugins.base import PluginRecord
from dockwriter.providers.base import Provider
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from dockwriter.cli.command import Command
    from dockwriter.core.context import BuildContext
    from dockwriter.providers.docker.builders import ImageBuilder
    from dockwriter.providers.python.toolchains import Toolchain
    from dockwriter.templating.base import TemplateEngine


def _instance(obj: Any) -> Any:
    return obj() if isinstance(obj, type) else obj


class Registry:
    """Everything dockwriter can use: plugins and what they added (providers
    and their steps, file operations, info providers, hooks).

    Each package works on its own ``copy()``, so a package's local plugins
    and hooks never leak into other packages.
    """

    def __init__(self) -> None:
        self.plugins: dict[str, PluginRecord] = {}
        self.providers: dict[str, Provider] = {}
        self.operations: dict[str, type[Operation]] = {}
        self.info_providers: dict[str, InfoProvider] = {}
        self.commands: dict[str, Command] = {}
        self.template_engines: dict[str, TemplateEngine] = {}
        self.template_filters: dict[str, Callable[..., Any]] = {}
        self.image_builders: dict[str, ImageBuilder] = {}
        self.toolchains: dict[str, Toolchain] = {}
        self.hooks = HookManager()

    @classmethod
    def with_plugins(cls) -> Registry:
        """A registry with every installed plugin (built-ins included) loaded."""
        from dockwriter.plugins.loader import load_entry_points

        reg = cls()
        load_entry_points(reg)
        return reg

    def copy(self) -> Registry:
        clone = Registry()
        clone.plugins = dict(self.plugins)
        clone.providers = dict(self.providers)
        clone.operations = dict(self.operations)
        clone.info_providers = dict(self.info_providers)
        clone.commands = dict(self.commands)
        clone.template_engines = dict(self.template_engines)
        clone.template_filters = dict(self.template_filters)
        clone.image_builders = dict(self.image_builders)
        clone.toolchains = dict(self.toolchains)
        clone.hooks = self.hooks.copy()
        return clone

    # Plugins

    def load_plugin(self, obj: Any, *, name: str, source: str) -> PluginRecord:
        """Register a plugin (``Plugin`` class or instance, module, or
        ``register(registry)`` function) and record what it added.

        Loading the same plugin from the same source twice does nothing.

        Raises:
            ConfigError: If another plugin with that name is loaded, or loading fails.
        """
        from dockwriter.plugins.loader import install

        existing = self.plugins.get(name)
        if existing is not None and existing.source == source:
            return existing
        if existing is not None:
            raise ConfigError(
                f"Plugin '{name}' from {source} clashes with the plugin of the same name "
                f"from {self.plugins[name].source}"
            )
        before = (
            set(self.providers),
            set(self.operations),
            set(self.info_providers),
            set(self.commands),
            set(self.template_engines) | {f"filter:{f}" for f in self.template_filters},
            set(self.image_builders),
            set(self.toolchains),
        )
        hooks_before = len(self.hooks)
        try:
            install(obj, self)
        except ConfigError as exc:
            raise ConfigError(f"Plugin '{name}' ({source}): {exc}") from exc
        except Exception as exc:
            raise ConfigError(f"Plugin '{name}' ({source}) failed to load: {exc}") from exc

        record = PluginRecord(
            name=name,
            source=source,
            description=str(getattr(obj, "description", "") or "").strip(),
            providers=sorted(set(self.providers) - before[0]),
            operations=sorted(set(self.operations) - before[1]),
            info=sorted(set(self.info_providers) - before[2]),
            commands=sorted(set(self.commands) - before[3]),
            templates=sorted(
                (set(self.template_engines) | {f"filter:{f}" for f in self.template_filters})
                - before[4]
            ),
            image_builders=sorted(set(self.image_builders) - before[5]),
            toolchains=sorted(set(self.toolchains) - before[6]),
            hooks=len(self.hooks) - hooks_before,
        )
        self.plugins[name] = record
        return record

    # Registration

    def register_provider(
        self, provider: Provider | type[Provider], *, replace: bool = False
    ) -> Provider:
        """Add a provider. ``replace=True`` swaps out one with the same name.

        To change a single step rather than a whole provider, give your step
        the same name and ``override = True``.
        """
        instance = _instance(provider)
        if not isinstance(instance, Provider):
            raise ConfigError(f"{provider!r} is not a dockwriter Provider")
        if instance.name in self.providers and not replace:
            raise ConfigError(
                f"A provider named '{instance.name}' is already registered. "
                "Use register_provider(..., replace=True) to replace it."
            )
        self.providers[instance.name] = instance
        return instance

    def register_operation(
        self, op_type: str, op_cls: type[Operation], *, replace: bool = False
    ) -> None:
        if not (isinstance(op_cls, type) and issubclass(op_cls, Operation)):
            raise ConfigError(f"{op_cls!r} must be a subclass of Operation")
        if op_type in self.operations and not replace:
            raise ConfigError(
                f"An operation named '{op_type}' is already registered. "
                "Use register_operation(..., replace=True) to replace it."
            )
        self.operations[op_type] = op_cls

    def register_info(
        self, provider: InfoProvider | type[InfoProvider], *, replace: bool = False
    ) -> InfoProvider:
        instance = _instance(provider)
        if not isinstance(instance, InfoProvider):
            raise ConfigError(f"{provider!r} is not an InfoProvider")
        if instance.name in self.info_providers and not replace:
            raise ConfigError(
                f"An info provider named '{instance.name}' is already registered. "
                "Use register_info(..., replace=True) to replace it."
            )
        self.info_providers[instance.name] = instance
        return instance

    def register_command(
        self, command: Command | type[Command], *, replace: bool = False
    ) -> Command:
        """Add a CLI subcommand."""
        from dockwriter.cli.command import Command

        instance = _instance(command)
        if not isinstance(instance, Command):
            raise ConfigError(f"{command!r} is not a dockwriter Command")
        if instance.name in self.commands and not replace:
            raise ConfigError(
                f"A command named '{instance.name}' is already registered. "
                "Use register_command(..., replace=True) to replace it."
            )
        self.commands[instance.name] = instance
        return instance

    def register_template_engine(
        self, engine: TemplateEngine | type[TemplateEngine], *, replace: bool = False
    ) -> TemplateEngine:
        """Add a template engine (selected by name or file suffix)."""
        from dockwriter.templating.base import TemplateEngine

        instance = _instance(engine)
        if not isinstance(instance, TemplateEngine):
            raise ConfigError(f"{engine!r} is not a TemplateEngine")
        if instance.name in self.template_engines and not replace:
            raise ConfigError(
                f"A template engine named '{instance.name}' is already registered. "
                "Use register_template_engine(..., replace=True) to replace it."
            )
        self.template_engines[instance.name] = instance
        return instance

    def register_template_filter(
        self, name: str, func: Callable[..., Any], *, replace: bool = False
    ) -> None:
        """Add a Jinja filter, usable as ``{{ value | name }}``."""
        if not callable(func):
            raise ConfigError(f"Template filter '{name}' must be callable")
        if name in self.template_filters and not replace:
            raise ConfigError(f"A template filter named '{name}' is already registered.")
        self.template_filters[name] = func

    def register_image_builder(
        self, builder: ImageBuilder | type[ImageBuilder], *, replace: bool = False
    ) -> ImageBuilder:
        """Add an image builder, selectable with ``[tool.dockwriter.docker] builder``."""
        from dockwriter.providers.docker.builders import ImageBuilder

        instance = _instance(builder)
        if not isinstance(instance, ImageBuilder):
            raise ConfigError(f"{builder!r} is not an ImageBuilder")
        if instance.name in self.image_builders and not replace:
            raise ConfigError(
                f"An image builder named '{instance.name}' is already registered. "
                "Use register_image_builder(..., replace=True) to replace it."
            )
        self.image_builders[instance.name] = instance
        return instance

    def register_toolchain(
        self, toolchain: Toolchain | type[Toolchain], *, replace: bool = False
    ) -> Toolchain:
        """Add a Python toolchain, selectable with ``[tool.dockwriter.python] toolchain``."""
        from dockwriter.providers.python.toolchains import Toolchain

        instance = _instance(toolchain)
        if not isinstance(instance, Toolchain):
            raise ConfigError(f"{toolchain!r} is not a Toolchain")
        if instance.name in self.toolchains and not replace:
            raise ConfigError(
                f"A toolchain named '{instance.name}' is already registered. "
                "Use register_toolchain(..., replace=True) to replace it."
            )
        self.toolchains[instance.name] = instance
        return instance

    def add_hook(self, hook: Hook) -> None:
        self.hooks.add(hook)

    # Lookup

    def operation(self, op_type: str) -> type[Operation]:
        if op_type not in self.operations:
            available = ", ".join(sorted(self.operations)) or "none"
            raise ConfigError(f"Unknown operation type '{op_type}'. Available: {available}")
        return self.operations[op_type]

    def steps(self, ctx: BuildContext) -> list[Step]:
        """All steps from all providers for one package, in registration order."""
        return [step for provider in self.providers.values() for step in provider.steps(ctx)]

    def config_keys(self) -> set[str]:
        """Config section names owned by providers."""
        return {p.config_key for p in self.providers.values() if p.config_key}
