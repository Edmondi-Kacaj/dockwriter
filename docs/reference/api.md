# Python API

Everything the CLI does is available from Python:

```python
import dockwriter

result = dockwriter.run("build", path="services/api", skip=["lint"])
for package in result.packages.values():
    print(package.name, package.status, f"{package.duration:.1f}s")
    for step in package.steps:
        print("  ", step.phase, step.name, step.status, step.duration)

for plan in dockwriter.plan("publish", all_packages=True):
    print(plan.describe())

workspace = dockwriter.load_workspace(".")
props = dockwriter.properties("api")          # {name: PropertyValue(value, source)}
```

On failure `run()` raises (`ConfigError`, `PlanError`, `LifecycleError`, or
`BuildFailed` with `keep_going=True`); `error.result` holds what had run.

To follow progress, pass a `Reporter`:

```python
class Progress(dockwriter.Reporter):
    def step_finished(self, ctx, step, result):
        print(ctx.name, step.name, result.status, result.duration)

dockwriter.run("build", reporter=Progress())
```

`dockwriter.Engine` gives full control (a custom `Registry`, several runs
sharing loaded plugins).
