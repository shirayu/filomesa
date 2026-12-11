"""Regression tests for timestamped E2E run identities."""

import os
import time
from datetime import UTC, datetime

import pytest

from tests.e2e.run_identity import build_e2e_run_id


def _set_timezone(monkeypatch: pytest.MonkeyPatch, timezone: str) -> None:
    monkeypatch.setenv("TZ", timezone)
    time.tzset()


def test_run_identity_uses_local_timezone_and_short_hash_suffix(monkeypatch: pytest.MonkeyPatch) -> None:
    original_timezone = os.environ.get("TZ")
    _set_timezone(monkeypatch, "Asia/Tokyo")
    try:
        run_id = build_e2e_run_id(
            now=datetime(2026, 9, 14, 16, 41, 11, 987654, tzinfo=UTC),
            nonce=b"run-id-test",
        )
    finally:
        if original_timezone is None:
            monkeypatch.delenv("TZ")
        else:
            monkeypatch.setenv("TZ", original_timezone)
        time.tzset()

    assert run_id == "2026-09-15T01-41-11.8b358f03"


def test_run_identity_keeps_same_local_second_runs_distinct(monkeypatch: pytest.MonkeyPatch) -> None:
    original_timezone = os.environ.get("TZ")
    _set_timezone(monkeypatch, "Asia/Tokyo")
    now = datetime(2026, 9, 14, 16, 41, 11, tzinfo=UTC)
    try:
        first = build_e2e_run_id(now=now, nonce=b"first")
        second = build_e2e_run_id(now=now, nonce=b"second")

        assert first == "2026-09-15T01-41-11.a7937b64"
        assert second == "2026-09-15T01-41-11.16367aac"
        assert first != second
    finally:
        if original_timezone is None:
            monkeypatch.delenv("TZ")
        else:
            monkeypatch.setenv("TZ", original_timezone)
        time.tzset()
