from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

# Regular expression pattern to match property placeholders of the form ${property_name}
_PROP_PATTERN = re.compile(r"\$\{([A-Za-z0-9_.:-]+)\}")
"""Module for handling property placeholders in strings.
    matches ${some.property_name-1} while preserving shell/compose ${VAR:-default}
    when not building a property
"""



def collect_git_properties(repo_dir: Path) -> dict[str, Any]:
    """Collect Git properties from the given repository directory.

    Args:
        repo_dir: The path to the Git repository.

    Returns:
        A dictionary containing Git properties such as commit hash, branch name, etc.

    Example:
        >>> collect_git_properties(Path("."))
        {
            'git.branch': 'main', 
            'git.commit_id': 'abc1234', 
            'git.closest_tag': 'v1.0.0', 
            'git.dirty': False
        }
    """
    def _git(*args: str) -> str:
        try:
            res = subprocess.run(
                ["git", *args],  # Run the git command with the provided arguments
                # Set the working directory to the Git repository path
                cwd=str(repo_dir),
                capture_output=True,  # Capture the command's output
                text=True,  # Return the output as a string
                check=True  # Raise CalledProcessError if the command fails
            )
            return res.stdout.strip()
        except subprocess.CalledProcessError:
            return ""

    # Collect Git branch, example: main
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    # Collect Git commit ID, example: abc1234
    commit_id = _git("rev-parse", "HEAD")
    # Collect the closest Git tag, example: v1.0.0
    closest_tag = _git("describe", "--tags", "--abbrev=0")
    # Collect Git dirty status, example: M file.txt
    dirty_porcelain = _git("status", "--porcelain")
    return {
        "git.branch": branch,
        "git.commit_id": commit_id,
        "git.closest_tag": closest_tag,
        "git.dirty": bool(dirty_porcelain)
    }


def flatten_dict(prefix: str, data: dict[str, Any], out: dict[str, Any]) -> None:
    """Flatten a nested dictionary into a single-level dictionary with dot-separated keys.

    Args:
        prefix: The prefix to prepend to each key.
        data: The nested dictionary to flatten.
        out: The output dictionary to store the flattened key-value pairs.

    Returns:
        None. The flattened key-value pairs are stored in the `out` dictionary.

    Example:
        data = {"a": {"b": 1}}
        out = {}
        flatten_dict("", data, out)
        # out will be {"a.b": 1}
    """
    for key, value in data.items():
        key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            flatten_dict(key, value, out)
        else:
            out[key] = value


def render_properties_text(
        content: str,
        props: dict[str, Any],
        strict: bool = False
) -> str:
    """Render the content by replacing placeholders with property values.

    Args:
        content: The content string containing placeholders.
        props: A dictionary of property values.
        strict: If True, raise an error for missing properties.

    Returns:
        The rendered content with placeholders replaced by property values.

    Example:
        >>> content = "Hello, ${name}!"
        >>> props = {"name": "World"}
        >>> render_properties_text(content, props)
        'Hello, World!'

        >>> render_properties_text(content, props, strict=True)
        'Hello, World!'

        >>> content = "Hello, ${name}! ${surname}"
        >>> # Missing 'surname' in props, so it will remain unchanged
        'Hello, World! ${surname}'

        >>> props = {"name": "World", "surname": None}
        >>> render_properties_text(content, props)
        'Hello, World! ${surname}'

        >>> render_properties_text(content, props, strict=True)
        Traceback (most recent call last):
        ...
        KeyError: "Property 'surname' not found in props"
    """

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in props and props[key] is not None:
            return str(props[key])
        if strict:
            raise KeyError(f"Property '{key}' not found in props")
        return match.group(0)
    return _PROP_PATTERN.sub(_replace, content)
