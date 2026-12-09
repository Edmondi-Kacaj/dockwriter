"""Info objects: facts about the package and its environment (git, project, build).

Each info object is a dataclass. Its fields automatically become properties
named ``<namespace>.<field>``, so adding a field (for example
``GitInfo.author``) makes ``${git.author}`` available everywhere with no other
change.
"""

from dockwriter.info.base import Info, InfoBag, InfoProvider
from dockwriter.info.build import BuildInfo, BuildInfoProvider
from dockwriter.info.git import GitInfo, GitInfoProvider
from dockwriter.info.project import ProjectInfo, ProjectInfoProvider

__all__ = [
    "BuildInfo",
    "BuildInfoProvider",
    "GitInfo",
    "GitInfoProvider",
    "Info",
    "InfoBag",
    "InfoProvider",
    "ProjectInfo",
    "ProjectInfoProvider",
]
