"""Tests for exception handler integration and helpers."""

import pytest

from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.error_handlers import ErrorHandler
from tests.factories import validate_json_object


class TestErrorHandlerIntegration:
    """Integration tests for ErrorHandler class."""

    @pytest.mark.asyncio
    async def test_to_http_exception_with_validation_error(self) -> None:
        """Test ErrorHandler.to_http_exception with ValidationErrorCode."""
        error = AppException(ValidationErrorCode.FIELD_INVALID, message="Custom message")
        http_exc = ErrorHandler.to_http_exception(error)

        assert http_exc.status_code == 422
        detail = validate_json_object(http_exc.detail)
        assert detail["error_code"] == "error.validation.fieldInvalid"
        assert detail["detail"] == "Custom message"

    @pytest.mark.asyncio
    async def test_to_http_exception_with_server_error(self) -> None:
        """Test ErrorHandler.to_http_exception with ServerErrorCode."""
        error = AppException(ServerErrorCode.INTERNAL_ERROR)
        http_exc = ErrorHandler.to_http_exception(error)

        assert http_exc.status_code == 500
        detail = validate_json_object(http_exc.detail)
        assert detail["error_code"] == "error.server.internalError"

    @pytest.mark.asyncio
    async def test_to_http_exception_with_details(self) -> None:
        """Test ErrorHandler.to_http_exception includes context dict."""
        error = AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="Invalid field",
            context={"field": "age", "value": -1},
        )
        http_exc = ErrorHandler.to_http_exception(error)

        assert http_exc.status_code == 422
        detail = validate_json_object(http_exc.detail)
        assert detail["error_code"] == "error.validation.fieldInvalid"
        assert detail["detail"] == "Invalid field"
        assert detail["context"] == {"field": "age", "value": -1}

    @pytest.mark.asyncio
    async def test_to_http_exception_without_message(self) -> None:
        """Test ErrorHandler.to_http_exception uses default message when not provided."""
        error = AppException(ServerErrorCode.INTERNAL_ERROR)
        http_exc = ErrorHandler.to_http_exception(error)

        assert http_exc.status_code == 500
        detail = validate_json_object(http_exc.detail)
        assert detail["error_code"] == "error.server.internalError"
        assert "detail" in detail

    @pytest.mark.asyncio
    async def test_to_http_exception_preserves_status_code_mapping(self) -> None:
        """Test that ErrorHandler correctly maps error codes to HTTP status codes."""
        # Validation error -> 422
        validation_error = AppException(ValidationErrorCode.FIELD_INVALID)
        validation_exc = ErrorHandler.to_http_exception(validation_error)
        assert validation_exc.status_code == 422

        # Server error -> 500
        server_error = AppException(ServerErrorCode.INTERNAL_ERROR)
        server_exc = ErrorHandler.to_http_exception(server_error)
        assert server_exc.status_code == 500
