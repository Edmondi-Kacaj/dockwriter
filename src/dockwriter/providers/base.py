from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, ClassVar, Generic, TypeVar

from pydantic import BaseModel

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext
    from dockwriter.steps.base import Step

C = TypeVar("C", bound=BaseModel)


class Provider(ABC):
    """A feature (Docker, templates, Python packaging...) that contributes steps.

    A provider may own one config section, ``[tool.dockwriter.<config_key>]``,
    validated by ``config_model``.
    """

    name: ClassVar[str]
    config_key: ClassVar[str | None] = None
    config_model: ClassVar[type[BaseModel] | None] = None

    @abstractmethod
    def steps(self, ctx: BuildContext) -> list[Step]:
        """The steps this provider adds for one package.

        Most providers return the same steps every time and use ``enabled()``
        on each step; ``ctx`` lets a provider create steps from config (as the
        shell provider does for ``[[tool.dockwriter.steps]]``).
        """


class ConfiguredProvider(Provider, Generic[C]):
    """A provider with a typed config section. Subclasses set ``config_key`` and
    ``config_model`` and read config with ``self.config(ctx)``."""

    config_key: ClassVar[str]
    config_model: ClassVar[type[BaseModel]]

    def config(self, ctx: BuildContext) -> C:
        return ctx.section(self.config_key, self.config_model)  # type: ignore[return-value]
