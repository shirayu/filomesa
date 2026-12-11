"""Fallback behavior for provider exception normalization."""

from __future__ import annotations

from typing import Any

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.providers.streaming_error_classifier import to_app_exception


def test_to_app_exception_falls_back_when_error_handler_does_not_raise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _noop_handle_api_error(
        exc: Exception,
        operation: str,
        *,
        request_payload: dict[str, Any] | None = None,
        inference_paused: bool = False,
    ) -> None:
        _ = (exc, operation, request_payload, inference_paused)

    monkeypatch.setattr(
        "filomesa.infrastructure.providers.streaming_error_classifier.OpenAIErrorHandler.handle_api_error",
        _noop_handle_api_error,
    )

    error = to_app_exception(RuntimeError("boom"), "stream chat")

    assert isinstance(error, AppException)
    assert error.error_code == ServerErrorCode.INTERNAL_ERROR
    assert error.message == "Failed to stream chat"
