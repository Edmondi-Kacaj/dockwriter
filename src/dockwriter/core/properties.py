"""Build properties: named values used in templates and tags.

Values come from layered sources (built-in info objects, config, environment,
command line). Later layers win. Every value remembers which layer set it, so
``config --explain`` style output is possible.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

# ${name}, where name uses letters, digits, "_" and ".". ":" and "-" are not
# allowed, so shell/compose forms like ${VAR:-default} never match.
# "$${name}" is an escape for a literal "${name}".
_PLACEHOLDER = re.compile(r"\$(\$?)\{([A-Za-z0-9_.]+)\}")


def flatten(data: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    """Flatten nested mappings into dot-separated keys.

    Example:
        >>> flatten({"a": {"b": 1}, "c": 2})
        {'a.b': 1, 'c': 2}
    """
    out: dict[str, Any] = {}
    for key, value in data.items():
        full = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, Mapping):
            out.update(flatten(value, full))
        else:
            out[full] = value
    return out


@dataclass(frozen=True)
class PropertyValue:
    """A property value and the layer it came from."""

    value: Any
    source: str


class PropertySet(Mapping[str, Any]):
    """Layered, read-mostly mapping of property names to values."""

    def __init__(self) -> None:
        self._values: dict[str, PropertyValue] = {}

    def add_layer(self, source: str, values: Mapping[str, Any]) -> None:
        """Add values from ``source``; they override earlier layers."""
        for key, value in flatten(values).items():
            self._values[key] = PropertyValue(value, source)

    def set(self, key: str, value: Any, source: str = "runtime") -> None:
        """Set one value."""
        self._values[key] = PropertyValue(value, source)

    def explain(self, key: str) -> PropertyValue | None:
        """Return the value and its source, or None."""
        return self._values.get(key)

    def __getitem__(self, key: str) -> Any:
        return self._values[key].value

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def render(
        self, text: str, *, strict: bool = False, extra: Mapping[str, Any] | None = None
    ) -> str:
        """Replace ``${name}`` placeholders in ``text``.

        Args:
            strict: Raise ``KeyError`` for an unknown placeholder instead of keeping it.
            extra: Additional values that take precedence for this call only.
        """
        return render_text(text, {**dict(self.items()), **(extra or {})}, strict=strict)


def render_text(content: str, props: Mapping[str, Any], *, strict: bool = False) -> str:
    """Replace ``${name}`` placeholders with values from ``props``.

    Example:
        >>> render_text("v${version} ${PORT:-80} $${x}", {"version": "1"})
        'v1 ${PORT:-80} ${x}'
    """

    def _replace(match: re.Match[str]) -> str:
        escaped, key = match.group(1), match.group(2)
        if escaped:
            return "${" + key + "}"
        value = props.get(key)
        if value is not None:
            return str(value)
        if strict:
            raise KeyError(f"Property '{key}' not found")
        return match.group(0)

    return _PLACEHOLDER.sub(_replace, content)
