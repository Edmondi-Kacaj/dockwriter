

import importlib
import importlib.util
from importlib.metadata import entry_points
from pathlib import Path

from cargo_pack.exceptions import CargoPackConfigError
from cargo_pack.registry import (
    ComponentRegistry,
    default_registry,
)

OPERATION_GROUPS = "cargo.operations"
PROVIDERS_GROUPS = "cargo.providers"


def load_into_registry(
    registry: ComponentRegistry = default_registry,
    extra_hook_files: list[Path] | None = None,
) -> ComponentRegistry:

    for ep in entry_points(group=OPERATION_GROUPS):
        try:
            operation_class = ep.load()
            registry.register_operation(ep.name, operation_class)
        except Exception as e:  # noqa: BLE001
            raise CargoPackConfigError(
                f"Failed to load operation {ep.name}: {e}"
            )

    for ep in entry_points(group=PROVIDERS_GROUPS):
        try:
            provider_class = ep.load()
            registry.register_provider(ep.name, provider_class)
        except Exception as e:  # noqa: BLE001
            raise CargoPackConfigError(
                f"Failed to load provider {ep.name}: {e}"
            )

    for hook_path in extra_hook_files or []:
        if hook_path.is_file():
            _execute_hook_file(hook_path, registry)

    return registry


def _execute_hook_file(hook_path: Path, registry: ComponentRegistry) -> None:
    module_name = f"cargo_user_hook_{abs(hash(str(hook_path.resolve())))}"
    spec = importlib.util.spec_from_file_location(module_name, str(hook_path))
    if spec is None or spec.loader is None:
        raise CargoPackConfigError(
            f"Unable to load hook module from {hook_path}")
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        raise CargoPackConfigError(
            f"Error executing hook script '{hook_path}': {exc}") from exc

    # Optional hook registration entry function: `register(registry)`
    from typing import Any
    register_fn: Any = getattr(module, "register", None)
    if callable(register_fn):
        register_fn(registry)
