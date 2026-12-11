"""Independent fixture coverage for W2 E2E failure classification."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from scripts.packages.test_quality.e2e_failure_classification import (
    E2EFailureClassification,
    classify_e2e_failure,
)
from scripts.packages.test_quality.e2e_failure_classification import (
    main as classification_main,
)

CRASH_LOG = """INFO request failed
Traceback (most recent call last):
  File \"server.py\", line 10, in handle
    raise RuntimeError(\"boom\")
RuntimeError: boom
"""
CLEAN_LOG = "INFO request completed\npytest assertion failed in the browser\n"


@pytest.mark.parametrize("pytest_exit_code", [1, 2, 130])
def test_non_timeout_traceback_is_server_runtime_failure(pytest_exit_code: int) -> None:
    assert (
        classify_e2e_failure(pytest_exit_code=pytest_exit_code, server_log=CRASH_LOG)
        is E2EFailureClassification.SERVER_RUNTIME_FAILURE
    )


@pytest.mark.parametrize("pytest_exit_code", [1, 2, 130])
def test_non_timeout_clean_log_is_assertion_failure(pytest_exit_code: int) -> None:
    assert (
        classify_e2e_failure(pytest_exit_code=pytest_exit_code, server_log=CLEAN_LOG)
        is E2EFailureClassification.ASSERTION_FAILURE
    )


def test_watchdog_timeout_takes_precedence_over_server_log() -> None:
    assert classify_e2e_failure(pytest_exit_code=124, server_log=CRASH_LOG) is E2EFailureClassification.WATCHDOG_TIMEOUT


def test_success_is_not_a_failure_classification() -> None:
    with pytest.raises(ValueError, match="non-zero"):
        classify_e2e_failure(pytest_exit_code=0, server_log=CLEAN_LOG)


@pytest.mark.parametrize(
    ("pytest_exit_code", "server_log", "expected"),
    [
        (1, CRASH_LOG, "server runtime failure"),
        (1, CLEAN_LOG, "assertion failure"),
        (124, CRASH_LOG, "watchdog timeout"),
    ],
)
def test_cli_prints_classification_and_keeps_helper_success(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytest_exit_code: int,
    server_log: str,
    expected: str,
) -> None:
    log_path = tmp_path / "server.log"
    log_path.write_text(server_log, encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        ["prog", "--pytest-exit-code", str(pytest_exit_code), "--server-log", str(log_path)],
    )
    assert classification_main() == 0
    assert capsys.readouterr().out.strip() == expected


def test_cli_rejects_missing_server_log(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["prog", "--pytest-exit-code", "1", "--server-log", str(tmp_path / "missing.log")],
    )
    assert classification_main() == 1
    assert "rejected" in capsys.readouterr().err
