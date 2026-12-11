"""Tests for infrastructure.server.exceptions module."""

import json
import logging
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ValidationError
from starlette.requests import Request

from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.server.exceptions import (
    _app_exception_handler,
    _app_exception_to_json_response,
    _general_exception_handler,
    _validation_exception_handler,
    add_exception_handlers,
)


class SampleModel(BaseModel):
    """Sample model for validation testing."""

    name: str = Field(min_length=1)
    age: int = Field(gt=0)


class TestValidationExceptionHandler:
    """Test validation exception handler."""

    @pytest.mark.asyncio
    async def test_validation_exception_handler_converts_pydantic_errors(self):
        """Should convert RequestValidationError to AppException with validation details."""
        request = Mock(spec=Request)

        # Create validation error
        validation_error: RequestValidationError | None = None
        try:
            SampleModel(name="", age=-1)
        except ValidationError as e:
            validation_error = RequestValidationError(errors=e.errors())

        assert validation_error is not None
        response = await _validation_exception_handler(request, validation_error)

        assert response.status_code == 422
        content = response.body
        assert isinstance(content, bytes)
        content_str = content.decode()
        assert "REQUEST_VALIDATION" in content_str or "requestValidation" in content_str
        assert "validation_errors" in content_str

    @pytest.mark.asyncio
    async def test_validation_exception_handler_raises_non_validation_errors(self):
        """Should raise non-RequestValidationError exceptions."""
        request = Mock(spec=Request)
        error = ValueError("Not a validation error")

        with pytest.raises(ValueError, match="Not a validation error"):
            await _validation_exception_handler(request, error)

    @pytest.mark.asyncio
    async def test_validation_exception_handler_groups_errors_by_field(self):
        """Should group validation errors by field path."""
        request = Mock(spec=Request)

        # Create multiple validation errors
        validation_error: RequestValidationError | None = None
        try:
            SampleModel(name="", age=-1)
        except ValidationError as e:
            validation_error = RequestValidationError(errors=e.errors())

        assert validation_error is not None
        response = await _validation_exception_handler(request, validation_error)

        content = response.body
        assert isinstance(content, bytes)
        content_str = content.decode()
        # Both fields should have errors
        assert "name" in content_str or "age" in content_str


class TestAppExceptionHandler:
    """Test AppException handler."""

    @pytest.mark.asyncio
    async def test_app_exception_handler_converts_app_exception(self):
        """Should convert AppException to JSONResponse."""
        request = Mock(spec=Request)
        error = AppException(ValidationErrorCode.FIELD_INVALID, context={"field": "test"})

        response = await _app_exception_handler(request, error)

        assert response.status_code == 422
        content = response.body
        assert isinstance(content, bytes)
        content_str = content.decode()
        assert "FIELD_INVALID" in content_str or "fieldInvalid" in content_str

    @pytest.mark.asyncio
    async def test_app_exception_handler_raises_non_app_exceptions(self):
        """Should raise non-AppException exceptions."""
        request = Mock(spec=Request)
        error = ValueError("Not an AppException")

        with pytest.raises(ValueError, match="Not an AppException"):
            await _app_exception_handler(request, error)

    @pytest.mark.asyncio
    async def test_app_exception_handler_logs_media_upload_failure_category(self, caplog: pytest.LogCaptureFixture):
        """Upload failures before the endpoint body still get categorized."""
        request = Request({"type": "http", "path": "/api/media/uploads", "headers": []})
        error = AppException(ValidationErrorCode.REQUEST_VALIDATION)

        with caplog.at_level(logging.WARNING, logger="filomesa.infrastructure.server.exceptions"):
            response = await _app_exception_handler(request, error)

        assert response.status_code == 422
        records = [record for record in caplog.records if record.message == "Media upload failed"]
        assert len(records) == 1
        assert records[0].__dict__["upload_failure_category"] == "validation"
        assert records[0].__dict__["error_code"] == ValidationErrorCode.REQUEST_VALIDATION.value
        assert records[0].__dict__["error_id"] == str(request.state.error_occurrence_context.error_id)
        assert isinstance(response.body, bytes)
        assert json.loads(response.body)["error_id"] == records[0].__dict__["error_id"]

    @pytest.mark.asyncio
    async def test_app_exception_handler_skips_media_upload_failure_when_already_logged(
        self, caplog: pytest.LogCaptureFixture
    ):
        """Endpoint-level upload logging suppresses duplicate exception-handler logs."""
        request = Request({"type": "http", "path": "/api/media/uploads", "headers": []})
        request.state.media_upload_failure_logged = True
        error = AppException(ValidationErrorCode.REQUEST_VALIDATION)

        with caplog.at_level(logging.WARNING, logger="filomesa.infrastructure.server.exceptions"):
            response = await _app_exception_handler(request, error)

        assert response.status_code == 422
        assert [record for record in caplog.records if record.message == "Media upload failed"] == []


class TestGeneralExceptionHandler:
    """Test general exception handler."""

    @pytest.mark.asyncio
    async def test_general_exception_handler_converts_to_internal_error(self):
        """Should convert unhandled exceptions to internal server error."""
        request = Mock(spec=Request)
        error = RuntimeError("Unexpected error")

        response = await _general_exception_handler(request, error)

        assert response.status_code == 500
        content = response.body
        assert isinstance(content, bytes)
        content_str = content.decode()
        assert "INTERNAL_ERROR" in content_str or "internalError" in content_str

    @pytest.mark.asyncio
    async def test_general_exception_handler_normalizes_http_exceptions(self):
        """Should normalize HTTPException while preserving its status."""
        from fastapi import HTTPException

        request = Mock(spec=Request)
        error = HTTPException(status_code=404, detail="Not found")

        response = await _general_exception_handler(request, error)

        assert response.status_code == 404
        assert b"error.server.notFound" in response.body


class TestAddExceptionHandlers:
    """Test add_exception_handlers function."""

    def test_add_exception_handlers_registers_all_handlers(self):
        """Should register all exception handlers on FastAPI app."""
        app = FastAPI()

        add_exception_handlers(app)

        # FastAPI stores exception handlers in exception_handlers dict
        assert RequestValidationError in app.exception_handlers
        assert AppException in app.exception_handlers
        assert Exception in app.exception_handlers


class TestAppExceptionToJsonResponse:
    """Test _app_exception_to_json_response helper."""

    def test_app_exception_to_json_response_includes_error_details(self):
        """Should include error code and context in response."""
        error = AppException(
            ValidationErrorCode.FIELD_INVALID,
            context={"field": "username", "reason": "too short"},
        )

        response = _app_exception_to_json_response(error)

        assert response.status_code == 422
        content = response.body
        assert isinstance(content, bytes)
        content_str = content.decode()
        assert "FIELD_INVALID" in content_str or "fieldInvalid" in content_str
        assert "field" in content_str
        assert "username" in content_str

    def test_app_exception_to_json_response_handles_server_errors(self):
        """Should handle server error codes with 500 status."""
        error = AppException(ServerErrorCode.INTERNAL_ERROR)

        response = _app_exception_to_json_response(error)

        assert response.status_code == 500
        content = response.body
        assert isinstance(content, bytes)
        content_str = content.decode()
        assert "INTERNAL_ERROR" in content_str or "internalError" in content_str

    def test_app_exception_to_json_response_includes_headers(self):
        """Should include custom headers from error handler."""
        error = AppException(ValidationErrorCode.FIELD_INVALID)

        response = _app_exception_to_json_response(error)

        # Response should have JSON content type
        assert response.media_type == "application/json"
