"""The built-in commands, registered by the ``cli`` plugin."""

from dockwriter.cli.commands.bakefile import BakefileCommand
from dockwriter.cli.commands.init import InitCommand
from dockwriter.cli.commands.packages import PackagesCommand
from dockwriter.cli.commands.plan import PlanCommand
from dockwriter.cli.commands.plugins import PluginsCommand
from dockwriter.cli.commands.properties import PropertiesCommand
from dockwriter.cli.commands.run import PhaseCommand, RunCommand

__all__ = [
    "BakefileCommand",
    "InitCommand",
    "PackagesCommand",
    "PhaseCommand",
    "PlanCommand",
    "PluginsCommand",
    "PropertiesCommand",
    "RunCommand",
]
