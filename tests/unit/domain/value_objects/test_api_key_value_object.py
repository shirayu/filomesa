"""Tests for API key value objects."""

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError
from pytest import MonkeyPatch

from filomesa.domain.constants import ApiKeySettings, ApiKeyValidationMessages
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.api_key import (
    HashedApiKey,
    PlainApiKey,
    normalize_api_key_name,
)


class PlainApiKeyModel(BaseModel):
    key: PlainApiKey


class HashedApiKeyModel(BaseModel):
    key: HashedApiKey


class TestNormalizeApiKeyName:
    """Test normalize_api_key_name helper."""

    def test_normalize_valid_name(self) -> None:
        """Valid names are stripped and returned."""
        assert normalize_api_key_name("  Test Key  ") == "Test Key"

    @pytest.mark.parametrize(
        ("raw", "error_code"),
        [
            (None, AuthErrorCode.API_KEY_NAME_REQUIRED),
            (123, AuthErrorCode.API_KEY_INVALID),
            ("", AuthErrorCode.API_KEY_NAME_REQUIRED),
            ("  ", AuthErrorCode.API_KEY_NAME_REQUIRED),
            ("a" * 101, AuthErrorCode.API_KEY_INVALID),
        ],
    )
    def test_normalize_invalid_inputs(self, raw: Any, error_code: Any) -> None:
        """Invalid inputs raise AppException with precise error code."""
        with pytest.raises(AppException) as exc_info:
            normalize_api_key_name(raw)
        assert exc_info.value.error_code == error_code

    def test_normalize_respects_dynamic_min_length(self, monkeypatch: MonkeyPatch) -> None:
        """Minimum length guard enforces the configured limit."""
        monkeypatch.setattr(ApiKeySettings, "MIN_NAME_LENGTH", 5)

        with pytest.raises(AppException) as exc_info:
            normalize_api_key_name("abcd")

        assert exc_info.value.error_code == AuthErrorCode.API_KEY_INVALID


class TestPlainApiKey:
    """Test PlainApiKey validation."""

    def test_validate_success(self) -> None:
        """Valid plain key passes validation."""
        key = PlainApiKey.validate("A" * 32)
        assert isinstance(key, PlainApiKey)
        assert str(key) == "A" * 32

    @pytest.mark.parametrize(
        "raw",
        [None, 123, "", "short", "A" * 200],
    )
    def test_validate_failure(self, raw: Any) -> None:
        """Invalid inputs raise AppException."""
        with pytest.raises(AppException) as exc_info:
            PlainApiKey.validate(raw)
        assert exc_info.value.error_code == AuthErrorCode.API_KEY_INVALID

    def test_validate_rejects_disallowed_characters(self) -> None:
        """A key meeting the length requirement but containing disallowed characters is rejected."""
        with pytest.raises(AppException) as exc_info:
            PlainApiKey.validate("invalid*chars!!!")
        assert exc_info.value.error_code == AuthErrorCode.API_KEY_INVALID
        assert exc_info.value.message == ApiKeyValidationMessages.INVALID_CHARACTERS

    def test_pydantic_schema_success(self) -> None:
        """Pydantic schema integration validates using custom schema."""
        model = PlainApiKeyModel.model_validate({"key": "A" * 32})
        assert isinstance(model.key, PlainApiKey)

    def test_pydantic_schema_error(self) -> None:
        """Invalid values surface as ValidationError with detail payload."""
        with pytest.raises(ValidationError) as exc_info:
            PlainApiKeyModel.model_validate({"key": "short"})

        error = exc_info.value.errors()[0]
        assert error["type"] == "api_key_invalid"

        ctx = error.get("ctx")
        assert isinstance(ctx, dict)
        assert ctx.get("error_code") == AuthErrorCode.API_KEY_INVALID.value


class TestHashedApiKey:
    """Test HashedApiKey validation."""

    def test_validate_success(self) -> None:
        """Valid hashed key passes validation."""
        hashed = HashedApiKey.validate("hashed-value")
        assert isinstance(hashed, HashedApiKey)

    @pytest.mark.parametrize("raw", [None, 123, ""])
    def test_validate_failure(self, raw: Any) -> None:
        """Invalid hashed key values raise AppException."""
        with pytest.raises(AppException) as exc_info:
            HashedApiKey.validate(raw)
        assert exc_info.value.error_code == AuthErrorCode.API_KEY_INVALID

    def test_pydantic_schema_failure(self) -> None:
        """Pydantic schema uses custom validator to raise structured error."""
        with pytest.raises(ValidationError) as exc_info:
            HashedApiKeyModel.model_validate({"key": ""})

        error = exc_info.value.errors()[0]
        assert error["type"] == "hashed_api_key_invalid"

        ctx = error.get("ctx")
        assert isinstance(ctx, dict)
        assert ctx.get("error_code") == AuthErrorCode.API_KEY_INVALID.value
