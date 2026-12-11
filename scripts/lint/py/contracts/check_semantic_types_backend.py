"""Check semantic identifier usage in Python production code."""

import argparse
import json
import sys
from pathlib import Path

from filomesa.infrastructure.console import rich_console
from scripts.packages.semantic_types.backend_scanner import check_backend, collect_backend_exemption_inventory
from scripts.packages.semantic_types.policy import load_policy


def run_check(root: Path = Path(".")) -> list[str]:
    return check_backend(root, load_policy(), validate_context_usage=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", action="store_true")
    args = parser.parse_args()
    if args.inventory:
        report = {
            "exemptions": collect_backend_exemption_inventory(Path("filomesa"), load_policy()),
            "language": "python",
        }
        rich_console.print_plain(json.dumps(report, indent=2, sort_keys=True))
        return 0
    issues = run_check()
    for issue in issues:
        rich_console.print_plain(issue)
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
