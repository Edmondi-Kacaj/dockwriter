from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from cargo_pack.context import BuildContext, LifecyclePhase
from cargo_pack.exceptions import CargoPackConfigError
from cargo_pack.operations.base import BaseOperation

OpT = TypeVar("OpT", bound=BaseOperation)
PhaseHook = Callable[[BuildContext], None]


class ComponentRegistry:

    def __init__(self) -> None:
        self._operations: dict[str, type[BaseOperation]] = {}
        self._providers: dict[str, Any] = {}
        self._before_hooks: dict[LifecyclePhase, list[PhaseHook]] = {
            p: [] for p in LifecyclePhase
        }
        self._after_hooks: dict[LifecyclePhase, list[PhaseHook]] = {
            p: [] for p in LifecyclePhase
        }

    def register_operation(
            self,
            opt_type: str,
            opt_cls: type[BaseOperation],
            *,
            override: bool = True
    ) -> type[BaseOperation]:
        """Register an operation class for a given operation type.

        Args:
            opt_type: The operation type as a string.
            opt_cls: The operation class to register.
            override: Whether to override an existing registration.

        Raises:
            CargoPackConfigError: If the operation class is not a subclass of BaseOperation
                or if the operation type is already registered and override is False.
        """

        if not issubclass(opt_cls, BaseOperation):
            raise CargoPackConfigError(
                f"Operation class {opt_cls} must be a subclass of BaseOperation")

        if opt_type in self._operations and not override:
            raise CargoPackConfigError(
                f"Operation type {opt_type} is already registered")

        self._operations[opt_type] = opt_cls

        return opt_cls

    def get_operation_class(self, opt_type: str) -> type[BaseOperation]:
        """Get the operation class for a given operation type.

        Args:
            opt_type: The operation type as a string.

        Raises:
            CargoPackConfigError: If the operation type is not registered.

        Returns:
            The operation class associated with the operation type.
        """
        if opt_type not in self._operations:
            available = ", ".join(self._operations.keys())
            raise CargoPackConfigError(
                f"Operation type {opt_type} is not registered. Available types: {available}")

        return self._operations[opt_type]

    def list_of_operations(self) -> list[str, type[BaseOperation]]:
        """List all registered operations.

        Returns:
            A list of tuples containing operation type and the associated operation class.
        """
        return list(self._operations.items())

    def register_provider(
            self,
            name: str,
            provider_or_cls: Any,
            *,
            override: bool = True
    ) -> Any:
        """Register a provider instance or class.

        Args:
            name: The name of the provider.
            provider_or_cls: The provider instance or class to register.
            override: Whether to override an existing registration.

        Raises:
            CargoPackConfigError: If the provider is already registered and override is False.

        Returns:
            The registered provider instance.
        """
        if name in self._providers and not override:
            raise CargoPackConfigError(
                f"Provider {name} is already registered")

        instance = provider_or_cls() if isinstance(
            provider_or_cls, type) else provider_or_cls
        self._providers[name] = instance
        return instance

    def remove_provider(self, name: str) -> None:
        """Remove a registered provider.

        Args:
            name: The name of the provider to remove.

        Raises:
            CargoPackConfigError: If the provider is not registered.
        """
        if name not in self._providers:
            raise CargoPackConfigError(
                f"Provider {name} is not registered")

        self._providers.pop(name)

    def list_providers(self) -> list[Any]:
        """List all registered providers.

        Returns:
            A list of registered provider instances.
        """
        return list(self._providers.values())

    def add_before_hook(self, phase: LifecyclePhase, hook: PhaseHook) -> None:
        """Add a before hook for a specific lifecycle phase.

        Args:
            phase: The lifecycle phase to attach the hook to.
            hook: The hook function to execute before the phase.
        """
        self._before_hooks[phase].append(hook)

    def add_after_hook(self, phase: LifecyclePhase, hook: PhaseHook) -> None:
        """Add an after hook for a specific lifecycle phase.

        Args:
            phase: The lifecycle phase to attach the hook to.
            hook: The hook function to execute after the phase.
        """
        self._after_hooks[phase].append(hook)

    def before_hooks(self, phase: LifecyclePhase) -> list[PhaseHook]:
        """Get all before hooks for a specific lifecycle phase.

        Args:
            phase: The lifecycle phase to retrieve hooks for.

        Returns:
            A list of before hook functions for the specified phase.
        """
        return list(self._before_hooks.get(phase, []))

    def after_hooks(self, phase: LifecyclePhase) -> list[PhaseHook]:
        """Get all after hooks for a specific lifecycle phase.

        Args:
            phase: The lifecycle phase to retrieve hooks for.

        Returns:
            A list of after hook functions for the specified phase.
        """
        return list(self._after_hooks.get(phase, []))


# Global default registry instance
default_registry = ComponentRegistry()