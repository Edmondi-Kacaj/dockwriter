"""``[tool.dockwriter.templates]``: render files into target/.

```toml
[tool.dockwriter.templates]
engine = "auto"                        # auto (by suffix), simple or jinja
"compose.tpl.yaml" = "compose.yaml"    # one file
"deploy/" = "deploy/"                  # a whole folder (.j2 suffixes dropped)
"Dockerfile.j2" = { dest = "Dockerfile", engine = "jinja" }
```
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import Field, model_validator

from dockwriter.config.schema import SectionModel
from dockwriter.core.artifacts import RenderedFiles
from dockwriter.core.errors import ConfigError
from dockwriter.core.phases import Phase
from dockwriter.providers.base import ConfiguredProvider
from dockwriter.steps.base import Step

if TYPE_CHECKING:
    from dockwriter.core.context import BuildContext
    from dockwriter.templating.base import TemplateEngine

AUTO = "auto"
DEFAULT_ENGINE = "simple"


class TemplateEntry(SectionModel):
    """One template: a file or a folder, with options."""

    dest: str
    engine: str | None = None
    strict: bool | None = None


class TemplatesConfig(SectionModel):
    """Settings, plus ``"source" = "dest"`` (or ``{ dest = ..., engine = ... }``)
    entries. Any key that isn't a setting is a template."""

    engine: str = AUTO
    """Default engine. ``auto``: by file suffix (``.j2`` -> jinja), else simple."""
    strict: bool | None = None
    """Fail on unknown names. Default: always for jinja, ``strict_props`` for simple."""
    search_path: list[str] = Field(default_factory=list)
    """Extra folders for Jinja ``{% include %}`` / ``{% import %}``."""
    files: dict[str, str | TemplateEntry] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _collect_files(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        settings = {"engine", "strict", "search_path", "files"}
        files = dict(data.get("files") or {})
        files.update({k: v for k, v in data.items() if k not in settings})
        return {**{k: v for k, v in data.items() if k in settings}, "files": files}

    def entries(self) -> dict[str, TemplateEntry]:
        return {
            src: TemplateEntry(dest=e) if isinstance(e, str) else e for src, e in self.files.items()
        }


@dataclass(frozen=True)
class RenderJob:
    """One source file rendered with one engine into one target file."""

    source: Path
    dest: Path
    engine: TemplateEngine | None
    """None: copied as is (a binary file in a template folder)."""
    strict: bool | None


class TemplateSet:
    """The templates of one package, resolved to files and engines."""

    def __init__(self, ctx: BuildContext, config: TemplatesConfig | None = None) -> None:
        self.ctx = ctx
        self.config = config or ctx.section("templates", TemplatesConfig)

    def __bool__(self) -> bool:
        return bool(self.config.files)

    def engine(self, name: str) -> TemplateEngine:
        engines = self.ctx.registry.template_engines
        if name not in engines:
            raise ConfigError(
                f"[{self.ctx.name}] Unknown template engine '{name}'. "
                f"Available: {', '.join(sorted(engines))}"
            )
        return engines[name]

    def _pick(self, path: Path, explicit: str | None) -> tuple[TemplateEngine, bool]:
        """The engine for ``path`` and whether it was chosen by suffix."""
        name = explicit or (self.config.engine if self.config.engine != AUTO else None)
        if name:
            return self.engine(name), False
        for engine in self.ctx.registry.template_engines.values():
            if path.suffix in engine.suffixes:
                return engine, True
        return self.engine(DEFAULT_ENGINE), False

    def jobs(self) -> list[RenderJob]:
        """Every file to render.

        Raises:
            ConfigError: For a missing source or an unknown engine.
        """
        ctx = self.ctx
        jobs: list[RenderJob] = []
        for src_rel, entry in self.config.entries().items():
            src = ctx.paths.source(src_rel)
            strict = entry.strict if entry.strict is not None else self.config.strict
            if src.is_file():
                engine, _ = self._pick(src, entry.engine)
                jobs.append(RenderJob(src, ctx.paths.in_target(entry.dest), engine, strict))
            elif src.is_dir():
                for file in sorted(p for p in src.rglob("*") if p.is_file()):
                    engine, by_suffix = self._pick(file, entry.engine)
                    rel = file.relative_to(src)
                    if by_suffix:
                        rel = rel.with_suffix("")
                    dest = ctx.paths.in_target(Path(entry.dest) / rel)
                    jobs.append(RenderJob(file, dest, engine, strict))
            else:
                raise ConfigError(f"[{ctx.name}] Template not found: {src}")
        return jobs

    def check(self) -> None:
        """Check every template's syntax (plan time)."""
        for job in self.jobs():
            text = _read_text(job.source)
            if job.engine is not None and text is not None:
                job.engine.check(text, self.ctx, source=job.source)

    def render(self, *, extra: dict[str, Any] | None = None) -> list[Path]:
        """Render every template into target/ and return the written paths."""
        written: list[Path] = []
        for job in self.jobs():
            text = _read_text(job.source)
            if text is None or job.engine is None:
                data = job.source.read_bytes()
                if not self.ctx.dry_run:
                    job.dest.parent.mkdir(parents=True, exist_ok=True)
                    job.dest.write_bytes(data)
            else:
                out = job.engine.render(
                    text, self.ctx, source=job.source, extra=extra, strict=job.strict
                )
                if not self.ctx.dry_run:
                    job.dest.parent.mkdir(parents=True, exist_ok=True)
                    # newline="" keeps the template's line endings; text mode would
                    # turn "\n" into "\r\n" on Windows.
                    job.dest.write_text(out, encoding="utf-8", newline="")
            written.append(job.dest)
        return written


def _read_text(path: Path) -> str | None:
    """The file's text with its line endings as they are, or None for a binary file."""
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return None


class RenderTemplatesStep(Step):
    """Render templates into target/."""

    name = "templates.render"
    phase = Phase.RENDER
    order = 20
    after = ("resources.operations",)
    produces = (RenderedFiles,)
    provider: TemplatesProvider

    def enabled(self, ctx: BuildContext) -> bool:
        return bool(self.provider.config(ctx).files)

    def check(self, ctx: BuildContext) -> None:
        TemplateSet(ctx, self.provider.config(ctx)).check()

    def run(self, ctx: BuildContext) -> None:
        written = TemplateSet(ctx, self.provider.config(ctx)).render()
        files = ctx.artifacts.get(RenderedFiles) or RenderedFiles()
        files.files.extend(p for p in written if p not in files.files)
        ctx.artifacts.put(files)


class TemplatesProvider(ConfiguredProvider[TemplatesConfig]):
    name = "templates"
    config_key = "templates"
    config_model = TemplatesConfig

    def steps(self, ctx: BuildContext) -> list[Step]:
        return [RenderTemplatesStep(self)]
