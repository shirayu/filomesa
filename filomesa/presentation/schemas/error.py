from typing import Any

from filomesa.domain.errors.response import ErrorResponseData


class ErrorResponse(ErrorResponseData):
    """Error response schema with enhanced validation."""


# Common API response definitions for OpenAPI documentation

STANDARD_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
}

AUTHENTICATED_ENDPOINT_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
}

LOGIN_ENDPOINT_RESPONSES: dict[int | str, dict[str, Any]] = {
    **AUTHENTICATED_ENDPOINT_RESPONSES,
    429: {
        "model": ErrorResponse,
        "headers": {
            "Retry-After": {
                "description": "Seconds before a new login attempt may be admitted.",
                "schema": {"type": "integer"},
            }
        },
    },
}

USER_PROFILE_MUTATION_RESPONSES: dict[int | str, dict[str, Any]] = {
    **AUTHENTICATED_ENDPOINT_RESPONSES,
    409: {"model": ErrorResponse},
}

USER_PASSWORD_MUTATION_RESPONSES: dict[int | str, dict[str, Any]] = {
    **AUTHENTICATED_ENDPOINT_RESPONSES,
}

ADMIN_ENDPOINT_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
}

ADMIN_USER_MUTATION_RESPONSES: dict[int | str, dict[str, Any]] = {
    **ADMIN_ENDPOINT_RESPONSES,
    409: {"model": ErrorResponse},
}

ADMIN_USER_PASSWORD_MUTATION_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
}

ADMIN_CREATE_USER_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
}

API_KEY_ENDPOINT_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse},
    403: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}

API_KEY_DEACTIVATE_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}

API_KEY_LIST_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}

CHAT_ENDPOINT_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse},
    401: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
    502: {"model": ErrorResponse},
    504: {"model": ErrorResponse},
}

MODEL_LEASE_ENDPOINT_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse},
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    500: {"model": ErrorResponse},
}
