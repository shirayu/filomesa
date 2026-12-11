"""Fail E2E tests that can block while reading an active Playwright stream."""

from __future__ import annotations

import sys

from filomesa.infrastructure.console import rich_console
from scripts.packages.test_quality.e2e_stream_response_reads import run_check as run_stream_response_read_check


def run_check():
    return run_stream_response_read_check()


def main() -> int:
    violations = run_check()
    for violation in violations:
        rich_console.print_plain(str(violation))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
