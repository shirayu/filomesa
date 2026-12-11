"""API key value objects."""

from typing import Any, Final

from pydantic_core import PydanticCustomError, core_schema

from filomesa.domain.constants import (
    ApiKeyNameValidationMessages,
    ApiKeySettings,
    ApiKeyValidationMessages,
    ApiKeyValidationSettings,
    HashedApiKeyValidationMessages,
)
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException

_ALLOWED_API_KEY_CHARS: Final[set[str]] = set(ApiKeyValidationSettings.ALLOWED_CHARS)


def normalize_api_key_name(raw_name: Any) -> str:
    """Normalize API key name and validate constraints."""
    if raw_name is None:
        raise AppException(AuthErrorCode.API_KEY_NAME_REQUIRED, ApiKeyNameValidationMessages.REQUIRED)
    if not isinstance(raw_name, str):
        raise AppException(AuthErrorCode.API_KEY_INVALID, ApiKeyNameValidationMessages.TYPE_MISMATCH)

    name = raw_name.strip()
    if not name:
        raise AppException(AuthErrorCode.API_KEY_NAME_REQUIRED, ApiKeyNameValidationMessages.REQUIRED)
    if len(name) < ApiKeySettings.MIN_NAME_LENGTH:
        raise AppException(AuthErrorCode.API_KEY_INVALID, ApiKeyNameValidationMessages.TOO_SHORT)
    if len(name) > ApiKeySettings.MAX_NAME_LENGTH:
        raise AppException(AuthErrorCode.API_KEY_INVALID, ApiKeyNameValidationMessages.TOO_LONG)

    return name


class PlainApiKey(str):
    """Plain text API key with validation."""

    @classmethod
    def validate(cls, value: Any) -> PlainApiKey:
        if value is None:
            raise AppException(AuthErrorCode.API_KEY_INVALID, ApiKeyValidationMessages.REQUIRED)
        if not isinstance(value, str):
            raise AppException(AuthErrorCode.API_KEY_INVALID, ApiKeyValidationMessages.TYPE_MISMATCH)
        if not value:
            raise AppException(AuthErrorCode.API_KEY_INVALID, ApiKeyValidationMessages.EMPTY)
        if len(value) < ApiKeySettings.MIN_KEY_LENGTH:
            raise AppException(AuthErrorCode.API_KEY_INVALID, ApiKeyValidationMessages.TOO_SHORT)
        if len(value) > ApiKeySettings.MAX_KEY_LENGTH:
            raise AppException(AuthErrorCode.API_KEY_INVALID, ApiKeyValidationMessages.TOO_LONG)

        if not all(char in _ALLOWED_API_KEY_CHARS for char in value):
            raise AppException(AuthErrorCode.API_KEY_INVALID, ApiKeyValidationMessages.INVALID_CHARACTERS)

        return cls(value)

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type: type[Any], handler: Any) -> core_schema.CoreSchema:
        del source_type, handler

        def _validate(value: Any) -> PlainApiKey:
            try:
                return cls.validate(value)
            except AppException as exc:
                detail = exc.message or ApiKeyValidationMessages.INVALID_CHARACTERS
                raise PydanticCustomError(
                    "api_key_invalid",
                    "API key validation failed",
                    {"detail": detail, "error_code": exc.error_code.value},
                ) from exc

        return core_schema.no_info_plain_validator_function(_validate)


class HashedApiKey(str):
    """Hashed API key type for type safety."""

    @classmethod
    def validate(cls, value: Any) -> HashedApiKey:
        if not isinstance(value, str):
            raise AppException(AuthErrorCode.API_KEY_INVALID, HashedApiKeyValidationMessages.TYPE_MISMATCH)
        if not value:
            raise AppException(AuthErrorCode.API_KEY_INVALID, HashedApiKeyValidationMessages.EMPTY)
        return cls(value)

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type: type[Any], handler: Any) -> core_schema.CoreSchema:
        del source_type, handler

        def _validate(value: Any) -> HashedApiKey:
            try:
                return cls.validate(value)
            except AppException as exc:
                detail = exc.message or HashedApiKeyValidationMessages.EMPTY
                raise PydanticCustomError(
                    "hashed_api_key_invalid",
                    "Hashed API key validation failed",
                    {"detail": detail, "error_code": exc.error_code.value},
                ) from exc

        return core_schema.no_info_plain_validator_function(_validate)


__all__ = [
    "PlainApiKey",
    "HashedApiKey",
    "normalize_api_key_name",
]
