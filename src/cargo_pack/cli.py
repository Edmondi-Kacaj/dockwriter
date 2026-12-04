from __future__ import annotations

import argparse
import sys
from pathlib import Path

from cargo_pack.context import LifecyclePhase
from cargo_pack.engine import LifecycleEngine
from cargo_pack.exceptions import CargoPackException


def _parse_kv(items: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for pair in items or []:
        if "=" not in pair:
            raise CargoPackException(
                f"Expected key=value in --set, got '{pair}'")
        k, v = pair.split("=", 1)
        out[k.strip()] = v
    return out


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cargo", description="Maven-style lifecycle CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Execute lifecycle phases")
    run_p.add_argument(
        "phases", nargs="*", help=f"Phases: {', '.join(p.value for p in LifecyclePhase)}")
    run_p.add_argument("-p", "--package", action="append",
                       dest="packages", help="Target package/module")
    run_p.add_argument("--all", action="store_true",
                       help="Run across all discovered workspace packages/modules")
    run_p.add_argument("--version", dest="version_override",
                       help="Override version")
    run_p.add_argument("--set", action="append",
                       dest="set_vars", help="Override variable key=value")
    run_p.add_argument("--no-clean", action="store_true",
                       help="Preserve existing target/ directory")
    run_p.add_argument("--dry-run", action="store_true",
                       help="Dry run without side effects")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "run":
            engine = LifecycleEngine()
            results = engine.execute_workspace(
                start_dir=Path.cwd(),
                package_names=args.packages,
                all_packages=args.all,
                phases=args.phases or None,
                cli_vars=_parse_kv(args.set_vars),
                version_override=args.version_override,
                clean=not args.no_clean,
                dry_run=args.dry_run,
            )
            for name, ctx in results.items():
                img = ctx.artifacts.get("pinned_image_ref") or ctx.artifacts.get(
                    "primary_image", "-")
                bundle = ctx.artifacts.get("bundle_path", "-")
                print(
                    f"[{name} v{ctx.project_version}] target={ctx.target_dir} image={img} bundle={bundle}")
    except CargoPackException as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
