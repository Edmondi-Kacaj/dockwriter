from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from dockwriter.core.errors import ConfigError

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext


class Operation(ABC):
    """One entry of ``[[tool.dockwriter.ops]]``.

    Subclasses set ``op_type`` (the ``type = "..."`` value) and implement
    ``validate`` and ``execute``. Register new ones through the
    ``dockwriter.operations`` entry point or ``registry.register_operation``.
    """

    op_type: ClassVar[str]

    def __init__(self, spec: dict[str, Any]) -> None:
        self.spec = spec
        self.required = bool(spec.get("required", False))

    def get(self, ctx: BuildContext, *keys: str) -> str:
        """Return the first of ``keys`` present in the spec.

        Raises:
            ConfigError: If none is present.
        """
        for key in keys:
            if self.spec.get(key) is not None:
                return str(self.spec[key])
        raise ConfigError(f"[{ctx.name}] '{self.op_type}' operation requires '{keys[0]}'")

    def validate(self, ctx: BuildContext) -> None:  # noqa: B027
        """Check the spec at plan time. Raise ConfigError if invalid."""

    @abstractmethod
    def execute(self, ctx: BuildContext) -> list[Path]:
        """Run the operation; return the paths created or changed."""
