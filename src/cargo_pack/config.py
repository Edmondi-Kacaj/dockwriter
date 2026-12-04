import os
import tomllib
from pathlib import Path
from typing import Any

from cargo_pack.context import DEFAULT_PHASES, BuildContext, LifecyclePhase
from cargo_pack.exceptions import CargoPackConfigError
from cargo_pack.properties import collect_git_properties, flatten_dict


def _load_toml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise CargoPackConfigError(f"Missing TOML file at: {path}")
    with path.open("rb") as fh:
        return tomllib.load(fh)


def find_workspace_root(start_dir: Path) -> Path:
    current = start_dir.resolve()
    for candidate in [current, *current.parents]:
        pyproject = candidate / "pyproject.toml"
        if pyproject.is_file():
            data = _load_toml(pyproject)
            if "workspace" in data.get("tool", {}).get("uv", {}):
                return candidate
    return current

def _load_module_manifest(module_dir: Path) -> tuple[str | None, str | None, dict[str, Any]]:
    name: str | None = None
    version: str | None = None
    cargo_cfg: dict[str, Any] = {}

    pyproject = module_dir / "pyproject.toml"
    if pyproject.is_file():
        py_data = _load_toml(pyproject)
        name = py_data.get("project", {}).get("name")
        version = py_data.get("project", {}).get("version")
        cargo_cfg.update(py_data.get("tool", {}).get("cargo", {}))

    cargo_toml = module_dir / "cargo.toml"
    if cargo_toml.is_file():
        fg_data = _load_toml(cargo_toml)
        pkg_sec = fg_data.get("package", {})
        name = pkg_sec.get("name") or fg_data.get("name") or name
        version = pkg_sec.get("version") or fg_data.get("version") or version
        merged = fg_data.get("cargo", fg_data)
        if isinstance(merged, dict):
            cargo_cfg.update(merged)

    return name, (str(version) if version is not None else None), cargo_cfg


def discover_workspace_packages(workspace_root: Path) -> dict[str, Path]:
    root_pyproject = workspace_root / "pyproject.toml"
    root_data = _load_toml(root_pyproject) if root_pyproject.is_file() else {}
    uv_workspace = root_data.get("tool", {}).get("uv", {}).get("workspace", {})

    packages: dict[str, Path] = {}
    root_name = root_data.get("project", {}).get("name")
    if root_name and "cargo" in root_data.get("tool", {}):
        packages[root_name] = workspace_root

    for pattern in uv_workspace.get("members", []):
        for match in sorted(workspace_root.glob(pattern)):
            if match.is_dir() and (match / "pyproject.toml").is_file():
                name, _, _ = _load_module_manifest(match)
                packages[name or match.name] = match.resolve()

    for cargo_file in sorted(workspace_root.rglob("cargo.toml")):
        mod_dir = cargo_file.parent.resolve()
        if mod_dir == workspace_root:
            continue
        name, _, _ = _load_module_manifest(mod_dir)
        packages[name or mod_dir.name] = mod_dir

    if not packages and root_name:
        packages[root_name] = workspace_root

    return packages


def order_packages_by_dependency(
    selected_names: list[str],
    all_packages: dict[str, Path],
) -> list[str]:
    selected_set = set(selected_names)
    deps_map: dict[str, set[str]] = {}

    for name in selected_names:
        _, _, cfg = _load_module_manifest(all_packages[name])
        raw_deps = set(cfg.get("depends_on", []))
        deps_map[name] = {d for d in raw_deps if d in selected_set and d != name}

    ordered: list[str] = []
    visited: set[str] = set()
    visiting: set[str] = set()

    def _visit(pkg: str) -> None:
        if pkg in visited:
            return
        if pkg in visiting:
            raise CargoPackConfigError(f"Circular depends_on involving '{pkg}'")
        visiting.add(pkg)
        for dep in sorted(deps_map.get(pkg, ())):
            _visit(dep)
        visiting.remove(pkg)
        visited.add(pkg)
        ordered.append(pkg)

    for name in selected_names:
        _visit(name)

    return ordered


def parse_phases(raw_phases: list[str] | None, cargo_cfg: dict[str, Any]) -> list[LifecyclePhase]:
    source = raw_phases if raw_phases else cargo_cfg.get("default_phases")
    if not source:
        return list(DEFAULT_PHASES)

    result: list[LifecyclePhase] = []
    for item in source:
        try:
            result.append(LifecyclePhase(item.strip().lower()))
        except ValueError as exc:
            valid = ", ".join(p.value for p in LifecyclePhase)
            raise CargoPackConfigError(f"Unknown phase '{item}'. Valid: {valid}") from exc
    return result


def build_context(
    package_dir: Path,
    workspace_root: Path,
    cli_vars: dict[str, str] | None = None,
    version_override: str | None = None,
    dry_run: bool = False,
) -> BuildContext:
    root_pyproject = workspace_root / "pyproject.toml"
    root_data = _load_toml(root_pyproject) if root_pyproject.is_file() else {}
    root_version = root_data.get("project", {}).get("version")

    mod_name, mod_version, cargo_cfg = _load_module_manifest(package_dir)
    project_name = mod_name or package_dir.name
    project_version = str(version_override or mod_version or root_version or "")
    if not project_version:
        raise CargoPackConfigError(f"Missing version for '{project_name}'")

    target_rel = cargo_cfg.get("target_dir", "target")
    dist_rel = cargo_cfg.get("dist_dir", f"{target_rel}/dist")
    target_dir = (package_dir / target_rel).resolve()
    dist_dir = (package_dir / dist_rel).resolve()

    variables: dict[str, Any] = {
        "project.name": project_name,
        "project.artifactId": project_name,
        "project.version": project_version,
        "project_name": project_name,
        "project_version": project_version,
    }
    variables.update(collect_git_properties(package_dir))

    for section in ("properties", "vars"):
        sec_data = cargo_cfg.get(section, {})
        if isinstance(sec_data, dict):
            flatten_dict("", sec_data, variables)

    for k, v in os.environ.items():
        if k.startswith("CARGO_VAR_") and len(k) > len("CARGO_VAR_"):
            variables[k[len("CARGO_VAR_") :].lower()] = v

    if cli_vars:
        variables.update(cli_vars)

    return BuildContext(
        project_name=project_name,
        project_version=project_version,
        project_root=package_dir.resolve(),
        workspace_root=workspace_root.resolve(),
        target_dir=target_dir,
        dist_dir=dist_dir,
        config=cargo_cfg,
        variables=variables,
        dry_run=dry_run,
    )