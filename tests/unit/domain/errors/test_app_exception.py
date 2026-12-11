"""Tests for AppException class."""

import pytest
from pydantic import TypeAdapter, ValidationError

from filomesa.domain.errors.codes import (
    AuthErrorCode,
    ChatErrorCode,
    DatabaseErrorCode,
    ErrorCategory,
    ErrorCode,
    ExternalApiErrorCode,
    MediaErrorCode,
    ProviderErrorCode,
    ServerErrorCode,
    ValidationErrorCode,
    build_app_exception,
)
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.response import ErrorResponseData


class TestAppException:
    """Test AppException class."""

    def test_error_code_enums_do_not_include_category_values(self) -> None:
        """Category metadata must not be exposed as error_code enum members."""
        category_values = {category.value for category in ErrorCategory}
        error_code_enums = (
            AuthErrorCode,
            ChatErrorCode,
            DatabaseErrorCode,
            ExternalApiErrorCode,
            ProviderErrorCode,
            ValidationErrorCode,
            ServerErrorCode,
            MediaErrorCode,
        )

        for error_code_enum in error_code_enums:
            assert category_values.isdisjoint({member.value for member in error_code_enum})

    def test_error_code_contract_rejects_category_values(self) -> None:
        """ErrorCode accepts only concrete error.* values."""
        with pytest.raises(ValidationError):
            TypeAdapter(ErrorCode).validate_python("externalApi")

    def test_error_code_category_property_uses_external_metadata(self) -> None:
        """Category lookup should keep the existing AppException behavior."""
        assert AuthErrorCode.INVALID_CREDENTIALS.category == ErrorCategory.AUTH
        assert ExternalApiErrorCode.OPENAI_ERROR.category == ErrorCategory.EXTERNAL
        assert ProviderErrorCode.PROVIDER_NOT_FOUND.category == ErrorCategory.PROVIDER

    def test_app_exception_initialization(self) -> None:
        """Test AppException initialization with basic parameters."""
        error_code = AuthErrorCode.INVALID_CREDENTIALS
        message = "Invalid username or password"

        exception = AppException(error_code=error_code, message=message)

        assert exception.error_code == error_code
        assert exception.message == message
        assert str(exception) == message
        assert exception.category == ErrorCategory.AUTH

    def test_app_exception_simplified_interface(self) -> None:
        """Test AppException simplified interface without details."""
        error_code = ValidationErrorCode.FIELD_REQUIRED
        message = "Field is required"

        exception = AppException(error_code=error_code, message=message)

        assert exception.error_code == error_code
        assert exception.message == message
        assert exception.category == ErrorCategory.VALIDATION

    def test_app_exception_category_property(self) -> None:
        """Test that category property returns correct category from error code."""
        auth_exception = AppException(error_code=AuthErrorCode.TOKEN_EXPIRED, message="Token expired")
        assert auth_exception.category == ErrorCategory.AUTH

        validation_exception = AppException(
            error_code=ValidationErrorCode.USER_ALREADY_EXISTS, message="User already exists"
        )
        assert validation_exception.category == ErrorCategory.VALIDATION

    def test_app_exception_is_exception_subclass(self) -> None:
        """Test that AppException is proper Exception subclass."""
        exception = AppException(error_code=AuthErrorCode.INVALID_CREDENTIALS, message="Test message")

        assert isinstance(exception, Exception)
        assert isinstance(exception, AppException)

    def test_app_exception_string_representation(self) -> None:
        """Test AppException string representation."""
        exception = AppException(error_code=AuthErrorCode.USER_INACTIVE, message="User is inactive")

        assert str(exception) == "User is inactive"

    def test_app_exception_without_message(self) -> None:
        """Test AppException without explicit message uses error code value for str()."""
        exception = AppException(error_code=AuthErrorCode.TOKEN_EXPIRED)

        assert exception.error_code == AuthErrorCode.TOKEN_EXPIRED
        assert exception.message is None
        assert str(exception) == AuthErrorCode.TOKEN_EXPIRED.value
        assert exception.category == ErrorCategory.AUTH

    def test_app_exception_with_none_message(self) -> None:
        """Test AppException with explicitly None message uses error code value for str()."""
        exception = AppException(error_code=ValidationErrorCode.FIELD_REQUIRED, message=None)

        assert exception.error_code == ValidationErrorCode.FIELD_REQUIRED
        assert exception.message is None
        assert str(exception) == ValidationErrorCode.FIELD_REQUIRED.value

    def test_error_category_serialized_values_are_stable(self) -> None:
        """Canonical category values remain part of the serialized error contract."""
        assert ErrorCategory.AUTH.value == "auth"
        assert ErrorCategory.EXTERNAL.value == "externalApi"

    def test_app_exception_context_metadata(self) -> None:
        """AppException should capture structured context for logging."""
        exception = AppException(
            error_code=AuthErrorCode.INVALID_CREDENTIALS,
            context={"attempts": 1, "realm": "console"},
        )

        assert exception.context == {"attempts": 1, "realm": "console"}
        payload = exception.to_log_payload()
        assert payload["context"] == {"attempts": 1, "realm": "console"}
        assert payload["error_code"] == AuthErrorCode.INVALID_CREDENTIALS.value

    def test_app_exception_to_log_payload_includes_message(self) -> None:
        """Explicit messages are propagated to the payload."""
        exception = AppException(
            error_code=AuthErrorCode.INVALID_CREDENTIALS,
            message="custom message",
        )

        payload = exception.to_log_payload()
        assert payload["message"] == "custom message"

    def test_app_exception_to_log_payload_includes_workflow_error_policy(self) -> None:
        """Workflow error policy metadata should be logged when provided."""
        exception = AppException(
            error_code=ValidationErrorCode.FIELD_INVALID,
            message="step execution failed",
            workflow_error_policy={
                "fallback": "stop_workflow",
                "on_error": "fail",
                "applied": "stop_workflow",
                "source": "fallback",
            },
        )

        payload = exception.to_log_payload()
        assert payload["workflow_error_policy"] == {
            "fallback": "stop_workflow",
            "on_error": "fail",
            "applied": "stop_workflow",
            "source": "fallback",
        }

    def test_build_app_exception_factory(self) -> None:
        """Factory helper should delegate to AppException with metadata."""
        exception = build_app_exception(
            AuthErrorCode.USER_NOT_FOUND,
            message="User lookup failed",
            context={"user_id": "123"},
        )

        assert isinstance(exception, AppException)
        assert exception.error_code == AuthErrorCode.USER_NOT_FOUND
        assert exception.message == "User lookup failed"
        assert exception.context == {"user_id": "123"}


class TestErrorResponseData:
    """Tests for ErrorResponseData helper."""

    def test_from_exception_builds_serializable_payload(self) -> None:
        """Valid AppException instances produce error response data."""
        exception = AppException(
            error_code=AuthErrorCode.INVALID_CREDENTIALS,
            message="Invalid credentials",
            context={"realm": "api"},
        )
        timestamp = "2024-01-01T00:00:00+00:00"

        error_response = ErrorResponseData.from_exception(exception, timestamp=timestamp)
        assert error_response.detail == "Invalid credentials"
        assert error_response.error_code == AuthErrorCode.INVALID_CREDENTIALS
        assert error_response.category == ErrorCategory.AUTH
        assert error_response.context == {"realm": "api"}
        assert error_response.timestamp == timestamp

        payload = error_response.to_dict()
        assert payload["detail"] == "Invalid credentials"
        assert payload["error_code"] == AuthErrorCode.INVALID_CREDENTIALS.value
        assert payload["category"] == ErrorCategory.AUTH.value
        assert payload["context"] == {"realm": "api"}
        assert payload["timestamp"] == timestamp

    def test_from_exception_propagates_workflow_error_policy(self) -> None:
        """Workflow policy resolution data should be exposed in response payloads."""
        exception = AppException(
            error_code=ValidationErrorCode.FIELD_INVALID,
            message="step failed",
            workflow_error_policy={
                "fallback": "continue",
                "on_error": "stop_workflow",
                "applied": "continue",
                "source": "fallback",
            },
        )

        error_response = ErrorResponseData.from_exception(exception, timestamp="2024-01-01T00:00:00+00:00")
        payload = error_response.to_dict()

        assert payload["workflow_error_policy"] == {
            "fallback": "continue",
            "on_error": "stop_workflow",
            "applied": "continue",
            "source": "fallback",
        }

    def test_from_exception_validates_input_type(self) -> None:
        """Non-AppException inputs raise a TypeError."""
        with pytest.raises(TypeError):
            ErrorResponseData.from_exception(object())
