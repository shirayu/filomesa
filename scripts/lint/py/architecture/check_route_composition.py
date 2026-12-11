"""Check production dispatch entries use the closed route composer."""

from __future__ import annotations

import argparse
from pathlib import Path

from filomesa.infrastructure.console import rich_console
from scripts.packages.route_composition.checker import RouteCompositionIssue
from scripts.packages.route_composition.checker import run_check as run_route_check


def run_check(root: Path = Path(".")) -> list[RouteCompositionIssue]:
    return run_route_check(root.resolve())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    issues = run_check(args.root)
    for issue in issues:
        rich_console.print_plain(str(issue))
    if issues:
        return 1
    rich_console.print_success("Application route composition is closed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
