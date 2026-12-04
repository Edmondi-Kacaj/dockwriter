
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from cargo_pack.context import BuildContext


class BaseOperation(ABC):

    opt_type: str = "base"

    def __init__(self, spec: dict[str, Any]) -> None:
        self.spec: dict[str, Any] = spec
        self.required: bool = bool(spec.get("required", False))

    @abstractmethod
    def validate(self, context: BuildContext) -> None:
        """Validate the operation's specification."""

        
    @abstractmethod
    def execute(self, context: BuildContext) -> list[str]:
        """Execute the operation with the given context."""
