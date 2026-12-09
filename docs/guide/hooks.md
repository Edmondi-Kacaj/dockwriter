# Hooks

Put hooks in `dockwriter_hooks.py` or a `dockwriter_hooks/` folder in a
package (that package only) or at the workspace root (every package):

```python
import time
from dockwriter.hooks import before, after, around, on_error, always

@before("build")                    # before a phase
def check(event):
    print("building", event.ctx.name)

@after(step="registry.push")        # after one step
def announce(event):
    print("pushed", event.ctx.properties["image.pinned_ref"])

@around(step="*")                   # around every step ("during")
def timer(event):
    started = time.monotonic()
    yield                           # the step runs here
    print(event.step.name, round(time.monotonic() - started, 2), "s")

@on_error("publish")                # when a phase fails
def alert(event):
    print("publish failed:", event.error)

@always("publish")                  # success or failure
def cleanup(event): ...
```
