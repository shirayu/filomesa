"""Regression tests for the E2E context fixture lifecycle."""

from __future__ import annotations

import pytest
from playwright.sync_api import BrowserContext

from tests.e2e import conftest as e2e_conftest


def test_invalid_cpu_throttle_is_rejected_before_context_creation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(e2e_conftest.CPU_THROTTLE_RATE_ENV, "invalid")
    context_creation_attempted = False

    def create_context() -> BrowserContext:
        nonlocal context_creation_attempted
        context_creation_attempted = True
        raise AssertionError("context creation must not run for invalid throttle configuration")

    with pytest.raises(pytest.UsageError, match="E2E_CPU_THROTTLE_RATE must be a positive number"):
        e2e_conftest._new_browser_context_with_cpu_throttle("chromium", create_context)

    assert context_creation_attempted is False
