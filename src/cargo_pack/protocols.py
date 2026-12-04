from __future__ import annotations

from typing import Protocol, runtime_checkable

from cargo_pack.context import BuildContext


@runtime_checkable
class ValidatorProvider(Protocol):
    name: str

    def validate(self, ctx: BuildContext) -> None: ...


@runtime_checkable
class TemplateRendererProvider(Protocol):
    name: str

    def render(self, ctx: BuildContext) -> None: ...


@runtime_checkable
class ImageBuilderProvider(Protocol):
    name: str

    def build(self, ctx: BuildContext) -> None: ...


@runtime_checkable
class PackagerProvider(Protocol):
    name: str

    def package(self, ctx: BuildContext) -> None: ...


@runtime_checkable
class PublisherProvider(Protocol):
    name: str

    def publish(self, ctx: BuildContext) -> None: ...