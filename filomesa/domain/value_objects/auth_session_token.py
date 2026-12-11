"""Auth session token value objects."""

from typing import Any, Final

from pydantic_core import core_schema

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException


class AuthSessionTokenSettings:
    """Auth session token format settings."""

    TOKEN_BYTES: Final[int] = 32
    MIN_TOKEN_LENGTH: Final[int] = 32
    SHA256_HEX_LENGTH: Final[int] = 64


class PlainAuthSessionToken(str):
    """Plain auth session token value object."""

    @classmethod
    def validate(cls, value: Any) -> PlainAuthSessionToken:
        if not isinstance(value, str):
            raise AppException(AuthErrorCode.TOKEN_INVALID, "Auth session token must be a string")
        if len(value) < AuthSessionTokenSettings.MIN_TOKEN_LENGTH:
            raise AppException(AuthErrorCode.TOKEN_INVALID, "Auth session token is too short")
        return cls(value)

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type: type[Any], handler: Any) -> core_schema.CoreSchema:
        del source_type, handler
        return core_schema.no_info_plain_validator_function(cls.validate)


class AuthSessionTokenHash(str):
    """Auth session token HMAC-SHA256 hash value object."""

    @classmethod
    def validate(cls, value: Any) -> AuthSessionTokenHash:
        if not isinstance(value, str):
            raise AppException(AuthErrorCode.TOKEN_INVALID, "Auth session token hash must be a string")
        if len(value) != AuthSessionTokenSettings.SHA256_HEX_LENGTH:
            raise AppException(AuthErrorCode.TOKEN_INVALID, "Auth session token hash must be a SHA-256 hex digest")
        try:
            int(value, 16)
        except ValueError as exc:
            raise AppException(AuthErrorCode.TOKEN_INVALID, "Auth session token hash must be hexadecimal") from exc
        return cls(value)

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type: type[Any], handler: Any) -> core_schema.CoreSchema:
        del source_type, handler
        return core_schema.no_info_plain_validator_function(cls.validate)


__all__ = [
    "AuthSessionTokenHash",
    "AuthSessionTokenSettings",
    "PlainAuthSessionToken",
]
