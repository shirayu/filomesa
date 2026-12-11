"""Tests for ErrorHandler with AppException support."""

from fastapi import HTTPException

from filomesa.domain.errors.codes import AuthErrorCode, ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.error_handlers import ErrorHandler, get_http_status_code
from tests.factories import validate_json_object


class TestErrorHandlerAppException:
    """Test ErrorHandler with new AppException."""

    def test_app_exception_to_http_exception_auth_error(self) -> None:
        """Test converting AuthenticationError to HTTPException."""
        exception = AppException(error_code=AuthErrorCode.INVALID_CREDENTIALS, message="Invalid username or password")

        http_exception = ErrorHandler.to_http_exception(exception)

        assert isinstance(http_exception, HTTPException)
        assert http_exception.status_code == 401

        detail = validate_json_object(http_exception.detail)
        assert detail["detail"] == "Invalid username or password"
        assert detail["error_code"] == "error.auth.invalidCredentials"
        assert detail["category"] == "auth"
        assert "timestamp" in detail

    def test_app_exception_to_http_exception_validation_error(self) -> None:
        """Test converting ValidationError to HTTPException."""
        exception = AppException(error_code=ValidationErrorCode.EMAIL_ALREADY_EXISTS, message="Email already exists")

        http_exception = ErrorHandler.to_http_exception(exception)

        assert http_exception.status_code == 409  # Conflict

        detail = validate_json_object(http_exception.detail)
        assert detail["detail"] == "Email already exists"
        assert detail["error_code"] == "error.validation.emailAlreadyExists"
        assert detail["category"] == "validation"

    def test_app_exception_to_dict_format(self) -> None:
        """Test AppException to dict conversion format using ErrorResponseData."""
        from filomesa.domain.errors.response import ErrorResponseData

        exception = AppException(error_code=AuthErrorCode.TOKEN_EXPIRED, message="Token has expired")

        error_data = ErrorResponseData.from_exception(exception)
        result = error_data.to_dict()

        assert result["detail"] == "Token has expired"
        assert result["error_code"] == "error.auth.tokenExpired"
        assert result["category"] == "auth"
        assert "timestamp" in result
        # Verify timestamp format (ISO format)
        timestamp = result["timestamp"]
        assert isinstance(timestamp, str)
        assert timestamp.endswith("Z") or "+" in timestamp

    def test_http_status_mapping_for_auth_errors(self) -> None:
        """Test HTTP status mapping for authentication errors."""
        # Test 401 for general auth errors
        status = get_http_status_code(AppException(AuthErrorCode.INVALID_CREDENTIALS, "Invalid"))
        assert status == 401

        # Test 403 for user inactive/not found
        status = get_http_status_code(AppException(AuthErrorCode.USER_INACTIVE, "Inactive"))
        assert status == 403

        status = get_http_status_code(AppException(AuthErrorCode.USER_NOT_FOUND, "Not found"))
        assert status == 403

    def test_http_status_mapping_for_validation_errors(self) -> None:
        """Test HTTP status mapping for validation errors."""
        # Test 409 for conflict errors
        status = get_http_status_code(AppException(ValidationErrorCode.USER_ALREADY_EXISTS, "Exists"))
        assert status == 409

        # Test 422 for general validation errors
        status = get_http_status_code(AppException(ValidationErrorCode.FIELD_REQUIRED, "Required"))
        assert status == 422

    def test_http_status_mapping_for_runtime_history_parent_errors(self) -> None:
        """Runtime history parent integrity errors use the established 422 mapping."""
        status = get_http_status_code(AppException(ChatErrorCode.INVALID_PARENT_RELATIONSHIP, "Dangling parent"))
        assert status == 422

    def test_app_exception_without_message_uses_default_message(self) -> None:
        """Test AppException without message has None detail."""
        exception = AppException(error_code=AuthErrorCode.TOKEN_EXPIRED)

        http_exception = ErrorHandler.to_http_exception(exception)

        assert isinstance(http_exception, HTTPException)
        assert http_exception.status_code == 401

        detail = validate_json_object(http_exception.detail)
        assert detail["detail"] is None
        assert detail["error_code"] == "error.auth.tokenExpired"
        assert detail["category"] == "auth"
