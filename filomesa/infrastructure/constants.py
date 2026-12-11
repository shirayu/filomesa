"""Infrastructure layer constants."""

from http import HTTPMethod
from typing import Final

from starlette.middleware.cors import SAFELISTED_HEADERS

from filomesa.domain.value_objects.system_config import SystemConfigDefaults


class LogConfigDefaults:
    """Logging configuration constants."""

    LEVEL: Final[str] = SystemConfigDefaults.LOGGING_LEVEL
    FORMAT: Final[str] = SystemConfigDefaults.LOGGING_FORMAT


class HTTPConfig:
    """HTTP and CORS configuration constants."""

    ALLOWED_METHODS: Final[list[str]] = [method.value for method in HTTPMethod]
    CORS_ALLOWED_HEADERS: Final[list[str]] = list(SAFELISTED_HEADERS) + [
        "Authorization",
        "X-Requested-With",
        "X-CSRF-Token",
    ]
