"""Utilities shared across presentation API modules."""

from collections.abc import Awaitable, Callable
from functools import wraps

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.error_handlers import ErrorHandler


def handle_app_exceptions[**P, R](handler: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """Wrap route handlers to convert AppException into HTTPException."""

    @wraps(handler)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return await handler(*args, **kwargs)
        except AppException as exc:
            raise ErrorHandler.to_http_exception(exc) from exc

    return wrapper
