"""Check production database calls do not receive unreviewed SQL strings."""

from __future__ import annotations

import sys
from pathlib import Path

from raw_sql_policy.checker import Violation
from raw_sql_policy.checker import run_check as _run_check


def run_check() -> list[Violation]:
    return _run_check(Path(__file__).resolve().parents[4])


def main() -> int:
    violations = run_check()
    if not violations:
        print("Raw SQL string policy check passed.")
        return 0
    for violation in violations:
        print(violation)
    return 1


if __name__ == "__main__":
    sys.exit(main())
