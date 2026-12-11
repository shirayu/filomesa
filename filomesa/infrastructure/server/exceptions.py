import logging
from collections.abc import Mapping

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.response import ErrorResponseData
from filomesa.domain.errors.validation import validation_error_context
from filomesa.domain.value_objects.media_upload_observability import classify_media_upload_failure
from filomesa.infrastructure.error_context import (
    ErrorRuntimeContext,
    get_or_create_error_runtime_context,
)
from filomesa.infrastructure.error_diagnostics import build_error_debug_details
from filomesa.infrastructure.error_handlers import ErrorHandler

logger = logging.getLogger(__name__)
_MEDIA_UPLOAD_PATH_SUFFIX = "/media/uploads"
_MEDIA_UPLOAD_FAILURE_LOGGED_STATE_KEY = "media_upload_failure_logged"


async def _validation_exception_handler(request: Request, exc: Exception):
    """Handle Pydantic validation errors and convert to ValidationError."""
    if not isinstance(exc, RequestValidationError):
        raise exc
    validation_error = AppException(
        ValidationErrorCode.REQUEST_VALIDATION,
        context=validation_error_context(exc),
    )
    _log_media_upload_failure_if_needed(request, validation_error)
    return _app_exception_to_json_response(
        validation_error,
        runtime_context=get_or_create_error_runtime_context(request),
        debug_exception=validation_error,
        source_location=_request_path(request),
    )


async def _app_exception_handler(request: Request, exc: Exception):
    """Handle AppException exceptions."""
    if not isinstance(exc, AppException):
        raise exc
    return build_app_exception_response(request, exc)


def build_app_exception_response(request: Request, error: AppException) -> JSONResponse:
    """Build the canonical error response for failures raised outside the router's exception handlers."""
    _log_media_upload_failure_if_needed(request, error)
    return _app_exception_to_json_response(
        error,
        runtime_context=get_or_create_error_runtime_context(request),
        debug_exception=error,
        source_location=_request_path(request),
    )


async def _general_exception_handler(request: Request, exc: Exception):
    """Handle all other unhandled exceptions."""
    if isinstance(exc, (HTTPException, StarletteHTTPException)):
        return await _http_exception_handler(request, exc)

    server_error = AppException(ServerErrorCode.INTERNAL_ERROR)
    _log_media_upload_failure_if_needed(request, server_error)
    return _app_exception_to_json_response(
        server_error,
        runtime_context=get_or_create_error_runtime_context(request),
        debug_exception=exc,
        source_location=_request_path(request),
    )


async def _http_exception_handler(request: Request, exc: Exception):
    """Normalize raw framework errors while preserving status and headers."""
    if not isinstance(exc, (HTTPException, StarletteHTTPException)):
        raise exc

    runtime_context = get_or_create_error_runtime_context(request)
    detail = getattr(exc, "detail", None)
    if isinstance(detail, dict):
        try:
            response_data = ErrorResponseData.model_validate(detail)
        except Exception:
            response_data = None
        if response_data is not None:
            if runtime_context.debug_enabled and response_data.debug is None:
                response_data = response_data.model_copy(
                    update={
                        "debug": build_error_debug_details(
                            exc,
                            source_location=_request_path(request),
                        )
                    }
                )
            return JSONResponse(
                status_code=exc.status_code,
                content=response_data.to_dict(),
                headers=exc.headers,
            )

    error_code = {
        404: ServerErrorCode.NOT_FOUND,
        405: ServerErrorCode.METHOD_NOT_ALLOWED,
    }.get(exc.status_code, ServerErrorCode.INTERNAL_ERROR)
    message = detail if isinstance(detail, str) else None
    error = AppException(error_code, message)
    return _app_exception_to_json_response(
        error,
        runtime_context=runtime_context,
        debug_exception=exc,
        source_location=_request_path(request),
        status_code=exc.status_code,
        headers=exc.headers,
    )


def add_exception_handlers(app: FastAPI) -> None:
    """Add global exception handlers to the FastAPI application."""
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
    app.add_exception_handler(AppException, _app_exception_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(HTTPException, _http_exception_handler)
    app.add_exception_handler(Exception, _general_exception_handler)


def _app_exception_to_json_response(
    error: AppException,
    *,
    runtime_context: ErrorRuntimeContext | None = None,
    debug_exception: BaseException | None = None,
    status_code: int | None = None,
    headers: Mapping[str, str] | None = None,
    source_location: str | None = None,
) -> JSONResponse:
    """Convert AppException to JSONResponse using ErrorHandler."""
    # Use centralized error handling logic
    if runtime_context is None and debug_exception is None and status_code is None and headers is None:
        http_exception = ErrorHandler.to_http_exception(error)
    else:
        debug = (
            build_error_debug_details(
                debug_exception or error,
                source_location=source_location,
            )
            if runtime_context is not None and runtime_context.debug_enabled
            else None
        )
        http_exception = ErrorHandler.to_http_exception(
            error,
            occurrence_context=runtime_context.occurrence if runtime_context is not None else None,
            debug=debug,
            status_code=status_code,
        )
        if headers is not None:
            http_exception.headers = headers

    return JSONResponse(
        status_code=http_exception.status_code,
        content=http_exception.detail,
        headers=http_exception.headers,
    )


def _log_media_upload_failure_if_needed(request: Request, error: AppException) -> None:
    path = str(request.url.path)
    if not path.endswith(_MEDIA_UPLOAD_PATH_SUFFIX):
        return
    if getattr(request.state, _MEDIA_UPLOAD_FAILURE_LOGGED_STATE_KEY, False):
        return
    setattr(request.state, _MEDIA_UPLOAD_FAILURE_LOGGED_STATE_KEY, True)

    runtime_context = get_or_create_error_runtime_context(request)
    logger.warning(
        "Media upload failed",
        extra={
            **runtime_context.occurrence.to_log_fields(),
            "upload_failure_category": classify_media_upload_failure(error.error_code).value,
            "error_code": error.error_code.value,
            "error_category": error.category.value,
            "path": path,
        },
    )


def _request_path(request: Request) -> str | None:
    url = getattr(request, "url", None)
    path = getattr(url, "path", None)
    return path if isinstance(path, str) else None
