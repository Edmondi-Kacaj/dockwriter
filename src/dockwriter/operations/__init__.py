"""File operations configured in ``[[tool.dockwriter.ops]]``. All writes stay inside target/."""

from dockwriter.operations.base import Operation
from dockwriter.operations.copy import CopyOperation
from dockwriter.operations.mkdir import MkdirOperation
from dockwriter.operations.move import MoveOperation
from dockwriter.operations.remove import RemoveOperation

__all__ = ["CopyOperation", "MkdirOperation", "MoveOperation", "Operation", "RemoveOperation"]
