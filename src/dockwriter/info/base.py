from __future__ import annotations

import dataclasses
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, ClassVar, TypeVar

from dockwriter.core.properties import flatten

if TYPE_CHECKING:
    from dockwriter.workspace.package import Package


@dataclasses.dataclass(frozen=True)
class Info:
    """Base class for info objects. Subclasses are frozen dataclasses."""

    namespace: ClassVar[str] = "info"

    def to_properties(self) -> dict[str, Any]:
        """Return ``{"<namespace>.<field>": value}`` for every field."""
        return flatten({self.namespace: dataclasses.asdict(self)})


InfoT = TypeVar("InfoT", bound=Info)


class InfoProvider(ABC):
    """Collects one ``Info`` object for a package."""

    name: ClassVar[str]

    @abstractmethod
    def collect(self, package: Package) -> Info:
        """Gather the facts. Must not fail the build for missing optional tools."""


class InfoBag:
    """The info objects collected for one package.

    Access by type (typed) or by namespace::

        ctx.info.get(GitInfo).branch
        ctx.info["git"].branch
    """

    def __init__(self, items: list[Info] | None = None) -> None:
        self._by_ns: dict[str, Info] = {i.namespace: i for i in items or []}

    def add(self, info: Info) -> None:
        self._by_ns[info.namespace] = info

    def get(self, kind: type[InfoT]) -> InfoT:
        """Return the info object of that type.

        Raises:
            KeyError: If no provider collected it.
        """
        item = self._by_ns.get(kind.namespace)
        if not isinstance(item, kind):
            raise KeyError(f"No '{kind.namespace}' info collected")
        return item

    def __getitem__(self, namespace: str) -> Info:
        return self._by_ns[namespace]

    def __contains__(self, namespace: str) -> bool:
        return namespace in self._by_ns

    def to_properties(self) -> dict[str, Any]:
        """All info objects as one flat property dict."""
        out: dict[str, Any] = {}
        for info in self._by_ns.values():
            out.update(info.to_properties())
        return out
