"""Tests for refresh token value objects."""

import pytest

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.refresh_token import PlainRefreshToken, RefreshTokenHash, RefreshTokenSettings


class TestPlainRefreshToken:
    def test_valid_token_is_accepted(self) -> None:
        token = PlainRefreshToken.validate("a" * RefreshTokenSettings.MIN_TOKEN_LENGTH)
        assert isinstance(token, PlainRefreshToken)

    def test_non_string_raises(self) -> None:
        with pytest.raises(AppException) as exc_info:
            PlainRefreshToken.validate(12345)
        assert exc_info.value.error_code == AuthErrorCode.TOKEN_INVALID

    def test_too_short_raises(self) -> None:
        short = "x" * (RefreshTokenSettings.MIN_TOKEN_LENGTH - 1)
        with pytest.raises(AppException) as exc_info:
            PlainRefreshToken.validate(short)
        assert exc_info.value.error_code == AuthErrorCode.TOKEN_INVALID

    def test_pydantic_schema_is_registered(self) -> None:
        schema = PlainRefreshToken.__get_pydantic_core_schema__(PlainRefreshToken, None)
        assert schema is not None


class TestRefreshTokenHash:
    def _valid_hash(self) -> str:
        return "a" * RefreshTokenSettings.SHA256_HEX_LENGTH

    def test_valid_hash_is_accepted(self) -> None:
        token = RefreshTokenHash.validate(self._valid_hash())
        assert isinstance(token, RefreshTokenHash)

    def test_non_string_raises(self) -> None:
        with pytest.raises(AppException) as exc_info:
            RefreshTokenHash.validate(12345)
        assert exc_info.value.error_code == AuthErrorCode.TOKEN_INVALID

    def test_wrong_length_raises(self) -> None:
        with pytest.raises(AppException) as exc_info:
            RefreshTokenHash.validate("abc")
        assert exc_info.value.error_code == AuthErrorCode.TOKEN_INVALID

    def test_non_hex_raises(self) -> None:
        non_hex = "z" * RefreshTokenSettings.SHA256_HEX_LENGTH
        with pytest.raises(AppException) as exc_info:
            RefreshTokenHash.validate(non_hex)
        assert exc_info.value.error_code == AuthErrorCode.TOKEN_INVALID

    def test_pydantic_schema_is_registered(self) -> None:
        schema = RefreshTokenHash.__get_pydantic_core_schema__(RefreshTokenHash, None)
        assert schema is not None
