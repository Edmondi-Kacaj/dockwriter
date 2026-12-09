from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, ClassVar

from dockwriter.info.base import Info, InfoProvider

if TYPE_CHECKING:
    from dockwriter.workspace.package import Package


@dataclass(frozen=True)
class BuildInfo(Info):
    """Properties: ``build.timestamp`` (ISO 8601, UTC) and ``build.date`` (YYYYMMDD)."""

    namespace: ClassVar[str] = "build"

    timestamp: str
    date: str


class BuildInfoProvider(InfoProvider):
    name = "build"

    def collect(self, package: Package) -> BuildInfo:
        now = datetime.now(UTC)
        return BuildInfo(timestamp=now.isoformat(timespec="seconds"), date=now.strftime("%Y%m%d"))
