"""Find and load plugins: installed entry points, local files and modules."""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
from importlib.metadata import entry_points
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any

from dockwriter.core.errors import ConfigError
from dockwriter.hooks.decorators import HOOKS_ATTR
from dockwriter.plugins.base import Plugin

if TYPE_CHECKING:
    from dockwriter.registry import Registry

ENTRY_POINT_GROUP = "dockwriter.plugins"


def import_file(path: Path) -> ModuleType:
    """Import a ``.py`` file as a fresh module (each package gets its own copy)."""
    resolved = path.resolve()
    digest = hashlib.sha1(str(resolved).encode()).hexdigest()[:12]
    spec = importlib.util.spec_from_file_location(f"dockwriter_local_{digest}", str(resolved))
    if spec is None or spec.loader is None:
        raise ConfigError(f"Unable to load plugin file {resolved}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise ConfigError(f"Error in plugin file '{resolved}': {exc}") from exc
    return module


def install(obj: Any, registry: Registry) -> None:
    """Register one plugin object into ``registry``.

    Accepted objects:

    - a ``Plugin`` subclass or instance;
    - a module: its functions decorated with ``@before``/``@after``/..., the
      ``Plugin`` subclasses it defines, and its ``register(registry)`` function;
    - a function ``register(registry)``.

    Raises:
        ConfigError: If ``obj`` is none of these, or registering fails.
    """
    if isinstance(obj, type) and issubclass(obj, Plugin):
        obj = obj()
    if isinstance(obj, Plugin):
        obj.register(registry)
    elif isinstance(obj, ModuleType):
        for value in vars(obj).values():
            for hook in getattr(value, HOOKS_ATTR, []):
                registry.add_hook(hook)
            if (
                isinstance(value, type)
                and issubclass(value, Plugin)
                and value is not Plugin
                and value.__module__ == obj.__name__
            ):
                value().register(registry)
        register_fn = getattr(obj, "register", None)
        if callable(register_fn):
            register_fn(registry)
    elif callable(obj):
        obj(registry)
    else:
        raise ConfigError(f"{obj!r} is not a dockwriter plugin")


def plugin_name(obj: Any, fallback: str) -> str:
    if isinstance(obj, Plugin) or (isinstance(obj, type) and issubclass(obj, Plugin)):
        return obj.name
    return fallback


def _looks_like_path(spec: str) -> bool:
    return spec.endswith(".py") or "/" in spec or "\\" in spec or spec.startswith(".")


def _display(path: Path, root: Path | None) -> str:
    if root is not None and path.is_relative_to(root):
        return path.relative_to(root).as_posix()
    return str(path)


def resolve_spec(
    spec: str, base: Path, *, root: Path | None = None, optional: bool = False
) -> list[tuple[str, Any, str]]:
    """Turn one ``plugins``/``hooks`` entry into ``(name, object, source)`` tuples.

    ``spec`` is a ``.py`` file or a folder of them (relative to ``base``), or
    an importable ``module`` / ``module:attribute``. Files in a folder whose
    name starts with ``_`` are ignored. A file plugin is named by its path
    relative to ``root`` (the workspace root).

    Raises:
        ConfigError: If the spec can't be found (unless ``optional``) or imported.
    """
    path = (base / spec).resolve()
    if path.is_file() and path.suffix == ".py":
        files = [path]
    elif path.is_dir():
        files = sorted(p for p in path.glob("*.py") if not p.name.startswith("_"))
    elif optional:
        return []
    elif _looks_like_path(spec):
        raise ConfigError(f"Plugin '{spec}' not found (looked for {path})")
    else:
        return [_resolve_module(spec)]
    return [(_display(f, root), import_file(f), str(f)) for f in files]


def _resolve_module(spec: str) -> tuple[str, Any, str]:
    module_name, _, attr = spec.partition(":")
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        raise ConfigError(f"Can't import plugin module '{module_name}': {exc}") from exc
    if not attr:
        return (module_name, module, module_name)
    try:
        obj = getattr(module, attr)
    except AttributeError as exc:
        raise ConfigError(f"Plugin '{spec}': '{module_name}' has no '{attr}'") from exc
    return (plugin_name(obj, spec), obj, spec)


def load_local(
    registry: Registry,
    base: Path,
    specs: list[str],
    *,
    root: Path | None = None,
    optional: bool = False,
) -> None:
    """Load the ``plugins`` (or ``hooks``) entries of one config into ``registry``."""
    for spec in specs:
        for name, obj, source in resolve_spec(spec, base, root=root, optional=optional):
            registry.load_plugin(obj, name=name, source=source)


def load_entry_points(registry: Registry) -> None:
    """Register every installed plugin in the ``dockwriter.plugins`` entry-point group."""
    for ep in sorted(entry_points(group=ENTRY_POINT_GROUP), key=lambda e: e.name):
        dist = getattr(ep, "dist", None)
        source = f"{dist.name} {dist.version}" if dist is not None else ep.value
        if dist is not None and dist.name == "dockwriter":
            source = "built-in"
        try:
            obj = ep.load()
        except Exception as exc:
            raise ConfigError(f"Failed to load plugin '{ep.name}' ({ep.value}): {exc}") from exc
        registry.load_plugin(obj, name=plugin_name(obj, ep.name), source=source)
