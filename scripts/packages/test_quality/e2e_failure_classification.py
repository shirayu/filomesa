"""Classify non-zero E2E runner outcomes without changing their exit status."""

from __future__ import annotations

import argparse
import sys
from enum import StrEnum
from pathlib import Path

WATCHDOG_TIMEOUT_EXIT_CODE = 124
UNHANDLED_TRACEBACK_MARKER = "Traceback (most recent call last):"


class E2EFailureClassification(StrEnum):
    """Closed vocabulary emitted by the E2E operations classifier."""

    SERVER_RUNTIME_FAILURE = "server runtime failure"
    ASSERTION_FAILURE = "assertion failure"
    WATCHDOG_TIMEOUT = "watchdog timeout"


def classify_e2e_failure(*, pytest_exit_code: int, server_log: str) -> E2EFailureClassification:
    """Classify a failed pytest run while leaving the runner's exit status untouched."""
    if pytest_exit_code == 0:
        raise ValueError("failure classification requires a non-zero pytest exit code")
    if pytest_exit_code == WATCHDOG_TIMEOUT_EXIT_CODE:
        return E2EFailureClassification.WATCHDOG_TIMEOUT
    if UNHANDLED_TRACEBACK_MARKER in server_log:
        return E2EFailureClassification.SERVER_RUNTIME_FAILURE
    return E2EFailureClassification.ASSERTION_FAILURE


def main() -> int:
    """Print a classification for the runner and return zero for the helper itself."""
    parser = argparse.ArgumentParser(description="Classify a failed E2E pytest run")
    parser.add_argument("--pytest-exit-code", type=int, required=True)
    parser.add_argument("--server-log", type=Path, required=True)
    arguments = parser.parse_args()

    try:
        server_log = arguments.server_log.read_text(encoding="utf-8")
        classification = classify_e2e_failure(
            pytest_exit_code=arguments.pytest_exit_code,
            server_log=server_log,
        )
    except (OSError, ValueError) as exc:
        print(f"E2E failure classification rejected: {exc}", file=sys.stderr)
        return 1

    print(classification.value)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
