"""CLI entrypoint for the blocking live-source Python cast policy."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from filomesa.infrastructure.console import rich_console
from scripts.packages.cast_inventory.python_inventory import Site, extract_python_sites
from scripts.packages.cast_inventory.python_policy import validate_python_live_policy


def run_check(
    root: Path = Path("."),
    *,
    extract_live_rows: Callable[[Path], Sequence[Site]] = extract_python_sites,
) -> list[str]:
    """Return live-source policy findings without writing files or CLI output."""
    try:
        rows = extract_live_rows(root)
    except (OSError, ValueError) as error:
        return [str(error)]

    return validate_python_live_policy(row.model_dump(mode="json") for row in rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    issues = run_check(args.root)
    for issue in issues:
        rich_console.print_plain(issue)
    if issues:
        return 1
    rich_console.print_success("Python cast policy is valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
