"""Retry shared E2E login fixtures after username-level admission contention."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping

LOGIN_ADMISSION_RETRY_TIMEOUT_SECONDS = 10


def post_login_with_retry[R](
    send: Callable[[], R],
    *,
    status_code: Callable[[R], int],
    response_headers: Callable[[R], Mapping[str, str]],
) -> R:
    """Retry only numeric Retry-After 429 responses within a bounded window."""
    deadline = time.monotonic() + LOGIN_ADMISSION_RETRY_TIMEOUT_SECONDS
    while True:
        response = send()
        if status_code(response) != 429:
            return response
        retry_after = response_headers(response).get("retry-after")
        if retry_after is None or not retry_after.isdecimal():
            return response
        wait_seconds = int(retry_after)
        remaining_seconds = deadline - time.monotonic()
        if wait_seconds <= 0 or wait_seconds >= remaining_seconds:
            return response
        time.sleep(wait_seconds)  # lint: allow-real-sleep - honor API Retry-After for a shared test account
