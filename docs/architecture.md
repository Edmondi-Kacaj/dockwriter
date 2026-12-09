# Architecture

dockwriter is a small core plus plugins. The core knows how to load config,
plan steps and run them with hooks. Everything that does real work (Docker,
templates, Python packaging, file operations, git info, shell commands) comes
from a plugin, and the built-in plugins register exactly like third-party
ones, through the `dockwriter.plugins` entry point.

## Folder layout

```
src/dockwriter/
├── __init__.py          Public API (run, plan, Engine, Step, Provider, Plugin, hooks...)
├── __main__.py          python -m dockwriter
├── api.py               run(), plan(), load_workspace(), properties()
├── engine.py            Engine: load workspace -> build context -> plan -> run with hooks
├── registry.py          Registry: plugins and what they added
├── results.py           RunResult, PackageResult, StepResult (status, timings, to_dict)
├── reporting.py         Reporter: progress events
├── cli/
│   ├── app.py           App: global options, dispatch, exit codes
│   ├── command.py       Command: one subcommand
│   ├── console.py       Console (colors, stdout/stderr) and ConsoleReporter
│   └── commands/        run + phase shortcuts, plan, packages, properties, plugins, init
├── core/                Plain building blocks, no plugin knowledge
│   ├── errors.py        DockwriterError, ConfigError, PlanError, LifecycleError
│   ├── phases.py        Phase enum and Maven-style phase selection
│   ├── paths.py         BuildPaths and the "never write outside" checks
│   ├── process.py       run_command: run a program for a step (dry-run, errors)
│   ├── properties.py    PropertySet: layered values with sources, ${...} rendering
│   ├── artifacts.py     Typed outputs: DockerImage, PythonDistributions, RenderedFiles, Bundle
│   └── context.py       BuildContext: everything a step can see
├── config/
│   ├── loader.py        Reads pyproject.toml / dockwriter.toml
│   └── schema.py        CoreConfig + SectionModel (pydantic, unknown keys rejected)
├── workspace/
│   ├── package.py       Package object
│   └── workspace.py     Workspace: discovery, selection, dependency order
├── info/                Info objects (facts -> properties)
│   ├── base.py          Info, InfoProvider, InfoBag
│   ├── git.py           GitInfo
│   ├── project.py       ProjectInfo
│   └── build.py         BuildInfo
├── hooks/
│   ├── hook.py          HookKind, Hook, HookEvent
│   ├── decorators.py    @before @after @around @on_error @always
│   └── manager.py       HookManager: runs a target wrapped by matching hooks
├── templating/          Template engines
│   ├── base.py          TemplateEngine, unflatten
│   ├── simple.py        SimpleEngine: ${name}
│   └── jinja.py         JinjaEngine: Jinja2 with dockwriter filters
├── plugins/
│   ├── base.py          Plugin, PluginRecord
│   ├── loader.py        Entry points, local files/folders, module:attribute
│   └── builtin.py       The built-in plugins: cli, core, info, files, shell, docker, python, bundle
├── steps/
│   ├── base.py          Step: name, phase, requires, produces, after, order
│   └── plan.py          Planner and Plan
├── operations/          File operations for [[tool.dockwriter.ops]]
│   ├── base.py          Operation
│   └── copy.py, move.py, mkdir.py, remove.py
└── providers/           Built-in plugins
    ├── base.py          Provider, ConfiguredProvider
    ├── core/            core.check-config
    ├── resources/       resources.operations
    ├── templates/       templates.render (TemplateSet -> RenderJob per file)
    ├── shell/           [[steps]]: your commands as steps
    ├── docker/          docker.tags, docker.build, registry.push
    │   ├── builder.py   DockerConfig, DockerProvider (config -> BuildRequest)
    │   ├── builders.py  ImageBuilder: BakeBuilder, DockerPyBuilder
    │   ├── bake.py      BakeFile, BakeTarget, Buildx (the docker buildx CLI)
    │   └── registry.py  RegistryConfig, registry.push
    ├── python/          python.lint, .typecheck, .test, .build, .publish
    │   ├── provider.py  PythonConfig, PythonProvider, the steps
    │   └── toolchains.py PythonProject, Toolchain: Uv, Poetry, Pip
    ├── compose/         compose.render, compose.check, compose.pin
    │   ├── document.py  ComposeDocument: the file as data (set_image, merge, dump)
    │   └── provider.py  ComposeConfig, ComposeProvider, ComposeCli
    └── bundle/          bundle.zip, bundle.pin
```

## The objects

| Object | What it is | How to extend |
|---|---|---|
| `Plugin` | A named bundle of providers, operations, info providers and hooks | Subclass `Plugin`, entry point or `plugins = [...]` |
| `Phase` | validate, render, build, package, publish | (fixed lifecycle) |
| `Step` | One unit of work in a phase. Declares `requires`, `produces`, `after`, `order`, `override` | Subclass `Step`, or `[[steps]]` in config |
| `Provider` | A feature that contributes steps and may own a config section | Subclass `Provider` / `ConfiguredProvider` |
| `Operation` | A file operation used in `[[tool.dockwriter.ops]]` | Subclass `Operation` |
| `Info` / `InfoProvider` | Facts about the package (git, project, build). Dataclass fields become properties | Subclass both |
| `Hook` | Your code before / around / after / on error of / always after a phase or step | Decorators |
| `Artifact` | Typed step output stored in `ctx.artifacts` | Subclass `Artifact` |
| `PropertySet` | Layered values used in `${...}` | `ctx.properties.set(...)` |
| `BuildContext` | What a step sees: package, paths, properties, info, artifacts, registry | — |
| `Registry` | The loaded plugins and everything they added | `register_*` methods |
| `TemplateEngine` | Renders template text (`simple`, `jinja`); picked by name or file suffix | Subclass, list in a plugin's `template_engines` |
| `ImageBuilder` | Builds and pushes images (`bake`, `docker`) from a `BuildRequest` | Subclass, list in a plugin's `image_builders` |
| `Toolchain` | How a Python project runs tools, builds and publishes (`uv`, `poetry`, `pip`); picked by `detect()` and `priority` | Subclass, list in a plugin's `toolchains` |
| `Command` | A CLI subcommand | Subclass, list in a plugin's `commands` |
| `Reporter` | Receives progress events (step started/finished, package finished...) | Subclass, pass to `run()` |
| `RunResult` / `PackageResult` / `StepResult` | What ran, its status and timing; `to_dict()` for JSON | — |

## How a run works

1. **Load plugins.** Installed plugins (built-ins included) come from the
   `dockwriter.plugins` entry point.
2. **Load the workspace.** `Workspace.load()` finds the root and every
   package, and validates each package's core config. The root's plugins
   (`[workspace] plugins`, `plugins`) and hook files are loaded once and apply
   to every package.
3. **Per package**, in `depends_on` order:
   1. Copy the registry and load the package's own plugins and hook files into
      the copy (so they never leak between packages).
   2. Create the `BuildContext`: paths, info objects, and property layers
      (info → images of earlier packages → `[workspace.properties]` →
      `[properties]` → `DOCKWRITER_VAR_*` → `--set`).
   3. **Plan.** The planner asks every provider for its steps, resolves
      overrides (a step with `override = true` replaces the step of the same
      name), checks the config of every enabled step, drops disabled steps and
      skipped ones (`--skip`, `DOCKWRITER_SKIP`, `[workspace] skip`, `skip`), orders each
      phase (producers before consumers, then `after`, then `order`), and
      fails early if a step `requires` an artifact no earlier planned step
      produces. Example: `run publish --only` fails before anything runs,
      because `registry.push` needs the image that `docker.build` makes.
   4. **Run.** Each phase runs wrapped by phase hooks; inside it, each step
      runs wrapped by step hooks. The reporter hears about each step, and its
      status and time go into the `RunResult`.
4. **Failures.** By default the run stops at the first failure, and the error
   carries the partial `RunResult` (`error.result`). With `keep_going`,
   packages that depend on a failed one are skipped, the others still build,
   and the run ends with `BuildFailed`.

The CLI is a thin layer: `App` builds an argparse parser from the
registry's commands, and each `Command` calls the engine. Why argparse and
not click/typer: no extra dependency, and plugin commands map directly onto
subparsers.

## Hooks

```
BEFORE hooks
AROUND hooks enter (lowest order = outermost)
    the phase or step
AROUND hooks exit
AFTER hooks       (success only)
ON_ERROR hooks    (failure only; the error is re-raised afterwards)
ALWAYS hooks      (both)
```

Targets: `@before("build")` is a phase hook; `@before(step="docker.build")`
is a step hook; `@around(step="*")` wraps every step; `@around("build",
step="*")` wraps every step of the build phase.

Hook files: `dockwriter_hooks.py` or `dockwriter_hooks/*.py` in a package
(that package only) or at the workspace root (every package). Change the
locations with `hooks = [...]` in `[tool.dockwriter]`. A hook file is loaded
like any local plugin, so it can also define `Plugin` classes or
`register(registry)`.

## Plugins

A plugin is any of:

- a `Plugin` subclass, which lists `providers`, `operations`, `info` and
  `hooks` (or overrides `register()`);
- a module: its decorated hook functions, its `Plugin` subclasses and its
  `register(registry)` are all used;
- a function `register(registry)`.

Load order, later ones can override earlier ones: installed (entry points) →
workspace root → package. Each plugin is recorded with its source and what it
added (`dockwriter plugins`). Two plugins with one name, or two providers,
operations or info providers with one name, are errors unless replaced on
purpose (`register_provider(..., replace=True)`).

Overriding a single step is done on the step: same `name`, `override =
True`. The override takes the original's place, so `skip`, hooks and
`after` that name it still apply. It must declare its own `requires` /
`produces`; for example a Python override of `docker.build` that produces a
`DockerImage` keeps `registry.push` working, a shell override does not.

Why not pluggy: dockwriter's extension points are steps and hooks with
phases, ordering, around/on-error semantics and artifact checks, which
pluggy's call-all-implementations model doesn't express. The `Plugin`
object plus entry points gives the same discovery with less indirection.

## Adding things

**A new property from git**: add a field to `GitInfo` and fill it in
`GitInfoProvider.collect()`. `${git.<field>}` works everywhere.

**A new kind of facts**: subclass `Info` (set `namespace`) and
`InfoProvider`, and list it in a plugin's `info`.

**A new feature**: subclass `ConfiguredProvider` with a `SectionModel`
config and one or more `Step`s, put it in a `Plugin`, and register that
under the `dockwriter.plugins` entry point (or `plugins = [...]`). The
config section `[tool.dockwriter.<config_key>]` is validated automatically,
and its steps show up in `dockwriter plan`, can be skipped, and can be hooked.

**A new file operation**: subclass `Operation`, and list it in a plugin's
`operations`.

**A template engine or Jinja filter**: subclass `TemplateEngine` (set
`name` and `suffixes`) and list it in a plugin's `template_engines`; add
filters with `template_filters = {"name": func}`.

**Another way to build images** (Podman, kaniko...): subclass `ImageBuilder`
(`build()` and `push()`), list it in a plugin's `image_builders`, and select
it with `[tool.dockwriter.docker] builder = "<name>"`.

**Another Python toolchain** (PDM, Hatch...): subclass `Toolchain` (`detect()`,
`run()`, `build()`, `publish()`, plus `name`, `executable` and `priority`;
lower priority is tried first), and list it in a plugin's `toolchains`. With
`toolchain = "auto"` it's picked when `detect()` matches; or select it by name.

**A command in the build**: no Python needed, add a `[[tool.dockwriter.steps]]`
entry.
