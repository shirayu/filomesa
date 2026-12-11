"""Warn-mode entrypoint for timing-dependent Python test source checks."""

from __future__ import annotations

import sys

from filomesa.infrastructure.console import rich_console
from scripts.packages.test_quality.time_dependence import Violation
from scripts.packages.test_quality.time_dependence import run_check as _run_check


def run_check() -> list[Violation]:
    """Run the pure timing-dependence checker using its default test root."""
    return _run_check()


def main() -> int:
    """Print all findings and return a nonzero exit code when any are found."""
    violations = run_check()
    for violation in violations:
        rich_console.print_plain(str(violation))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
