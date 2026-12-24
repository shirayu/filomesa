"""Validate registered active task split manifests."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from filomesa.infrastructure.console import rich_console
from scripts.packages.task_split_adapters.render_ref_safety import ADAPTER_ID, RENDER_REF_SAFETY_ADAPTER
from scripts.packages.task_split_contract.repository import check_registry


def run_check(root: Path = Path(".")) -> list[str]:
    repository = root.resolve()
    issues = check_registry(repository, {ADAPTER_ID: RENDER_REF_SAFETY_ADAPTER})
    return issues


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    issues = run_check(args.root)
    for issue in issues:
        rich_console.print_plain(issue)
    if issues:
        return 1
    rich_console.print_success("Task split contracts are valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
