"""Fail gate for the closed E2E existence scenario inventory."""

from __future__ import annotations

import sys

from filomesa.infrastructure.console import rich_console
from scripts.packages.test_quality.e2e_existence_scenarios import Violation
from scripts.packages.test_quality.e2e_existence_scenarios import run_check as _run_check


def run_check() -> list[Violation]:
    return _run_check()


def main() -> int:
    violations = run_check()
    for violation in violations:
        rich_console.print_plain(str(violation))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
