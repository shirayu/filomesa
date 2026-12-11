"""Tests for check_error_codes extraction and prefix-consistency helpers."""

import json
from pathlib import Path
from typing import Any

import pytest

from scripts.lint.py.contracts.check_error_codes import (
    check_error_code_prefix_consistency,
    extract_error_categories_from_python,
    extract_error_category_keys_from_json,
    extract_error_codes_from_python,
    extract_error_keys_from_json,
    extract_http_status_mappings,
)


@pytest.fixture
def tmp_json_file(tmp_path: Path) -> Path:
    """Create a temporary JSON localization file."""
    return tmp_path / "en.json"


class TestCheckErrorCodePrefixConsistency:
    """Tests for check_error_code_prefix_consistency function."""

    def test_consistent_prefix(self, tmp_codes_file: Path) -> None:
        """Test that consistent prefixes pass validation."""
        code = """
class ErrorCategory:
    AUTH = "auth"
    DATABASE = "database"

class CategorizedErrorCode:
    pass

class AuthErrorCode(CategorizedErrorCode):
    _category = ErrorCategory.AUTH
    INVALID_CREDENTIALS = "error.auth.invalid_credentials"
    TOKEN_EXPIRED = "error.auth.token_expired"
"""
        tmp_codes_file.write_text(code)
        violations = check_error_code_prefix_consistency(tmp_codes_file)
        assert len(violations) == 0

    def test_inconsistent_prefix(self, tmp_codes_file: Path) -> None:
        """Test that inconsistent prefixes are detected."""
        code = """
class ErrorCategory:
    AUTH = "auth"

class CategorizedErrorCode:
    pass

class AuthErrorCode(CategorizedErrorCode):
    _category = ErrorCategory.AUTH
    INVALID_CREDENTIALS = "error.database.invalid_credentials"
"""
        tmp_codes_file.write_text(code)
        violations = check_error_code_prefix_consistency(tmp_codes_file)
        assert len(violations) == 1
        assert violations[0].class_name == "AuthErrorCode"
        assert violations[0].expected_prefix == "error.auth."

    def test_multiple_error_code_classes(self, tmp_codes_file: Path) -> None:
        """Test handling of multiple error code classes."""
        code = """
class ErrorCategory:
    AUTH = "auth"
    DATABASE = "database"

class CategorizedErrorCode:
    pass

class AuthErrorCode(CategorizedErrorCode):
    _category = ErrorCategory.AUTH
    INVALID_CREDENTIALS = "error.auth.invalid_credentials"

class DatabaseErrorCode(CategorizedErrorCode):
    _category = ErrorCategory.DATABASE
    CONNECTION_ERROR = "error.database.connection_error"
"""
        tmp_codes_file.write_text(code)
        violations = check_error_code_prefix_consistency(tmp_codes_file)
        assert len(violations) == 0

    def test_direct_string_category(self, tmp_codes_file: Path) -> None:
        """Test handling of direct string category values."""
        code = """
class CategorizedErrorCode:
    pass

class AuthErrorCode(CategorizedErrorCode):
    _category = "auth"
    INVALID_CREDENTIALS = "error.auth.invalid_credentials"
"""
        tmp_codes_file.write_text(code)
        violations = check_error_code_prefix_consistency(tmp_codes_file)
        assert len(violations) == 0


class TestExtractErrorCodesFromPython:
    """Tests for extract_error_codes_from_python function."""

    def test_extract_error_codes(self, tmp_codes_file: Path) -> None:
        """Test extraction of error codes from Python file."""
        code = """
class AuthErrorCode:
    INVALID_CREDENTIALS = "error.auth.invalid_credentials"
    TOKEN_EXPIRED = "error.auth.token_expired"

class DatabaseErrorCode:
    CONNECTION_ERROR = "error.database.connection_error"
"""
        tmp_codes_file.write_text(code)
        error_codes = extract_error_codes_from_python(tmp_codes_file)
        assert len(error_codes) == 3
        assert "error.auth.invalid_credentials" in error_codes
        assert "error.auth.token_expired" in error_codes
        assert "error.database.connection_error" in error_codes

    def test_ignore_non_error_codes(self, tmp_codes_file: Path) -> None:
        """Test that non-error-code values are ignored."""
        code = """
class AuthErrorCode:
    INVALID_CREDENTIALS = "error.auth.invalid_credentials"
    MAX_RETRY = 3
    TIMEOUT = "30s"
"""
        tmp_codes_file.write_text(code)
        error_codes = extract_error_codes_from_python(tmp_codes_file)
        assert len(error_codes) == 1
        assert "error.auth.invalid_credentials" in error_codes

    def test_empty_file(self, tmp_codes_file: Path) -> None:
        """Test extraction from empty file."""
        tmp_codes_file.write_text("")
        error_codes = extract_error_codes_from_python(tmp_codes_file)
        assert len(error_codes) == 0


class TestExtractErrorCategoriesFromPython:
    """Tests for extract_error_categories_from_python function."""

    def test_extract_categories(self, tmp_codes_file: Path) -> None:
        """Test extraction of error categories."""
        code = """
class ErrorCategory:
    AUTH = "auth"
    DATABASE = "database"
    CHAT = "chat"
"""
        tmp_codes_file.write_text(code)
        categories = extract_error_categories_from_python(tmp_codes_file)
        assert len(categories) == 3
        assert "auth" in categories
        assert "database" in categories
        assert "chat" in categories

    def test_no_error_category_class(self, tmp_codes_file: Path) -> None:
        """Test file without ErrorCategory class."""
        code = """
class SomeOtherClass:
    VALUE = "test"
"""
        tmp_codes_file.write_text(code)
        categories = extract_error_categories_from_python(tmp_codes_file)
        assert len(categories) == 0


class TestExtractErrorKeysFromJson:
    """Tests for extract_error_keys_from_json function."""

    def test_extract_error_keys(self, tmp_json_file: Path) -> None:
        """Test extraction of error keys from JSON."""
        data: dict[str, Any] = {
            "error": {
                "auth": {"invalid_credentials": "Invalid credentials", "token_expired": "Token expired"},
                "database": {"connection_error": "Database connection error"},
            },
            "other": {"key": "value"},
        }
        tmp_json_file.write_text(json.dumps(data))
        error_keys = extract_error_keys_from_json(tmp_json_file)
        assert len(error_keys) == 3
        assert "error.auth.invalid_credentials" in error_keys
        assert "error.auth.token_expired" in error_keys
        assert "error.database.connection_error" in error_keys

    def test_nested_error_keys(self, tmp_json_file: Path) -> None:
        """Test extraction of nested error keys."""
        data = {
            "error": {
                "auth": {"user": {"not_found": "User not found", "locked": "User account is locked"}},
            }
        }
        tmp_json_file.write_text(json.dumps(data))
        error_keys = extract_error_keys_from_json(tmp_json_file)
        assert len(error_keys) == 2
        assert "error.auth.user.not_found" in error_keys
        assert "error.auth.user.locked" in error_keys

    def test_empty_json(self, tmp_json_file: Path) -> None:
        """Test extraction from empty JSON."""
        tmp_json_file.write_text("{}")
        error_keys = extract_error_keys_from_json(tmp_json_file)
        assert len(error_keys) == 0


class TestExtractErrorCategoryKeysFromJson:
    """Tests for extract_error_category_keys_from_json function."""

    def test_extract_category_keys(self, tmp_json_file: Path) -> None:
        """Test extraction of error category keys."""
        data = {
            "error": {
                "auth": {"invalid_credentials": "Invalid credentials"},
                "database": {"connection_error": "Connection error"},
                "chat": {"message_too_long": "Message too long"},
            }
        }
        tmp_json_file.write_text(json.dumps(data))
        category_keys = extract_error_category_keys_from_json(tmp_json_file)
        assert len(category_keys) == 3
        assert "error.auth" in category_keys
        assert "error.database" in category_keys
        assert "error.chat" in category_keys

    def test_no_error_section(self, tmp_json_file: Path) -> None:
        """Test JSON without error section."""
        data = {"other": {"key": "value"}}
        tmp_json_file.write_text(json.dumps(data))
        category_keys = extract_error_category_keys_from_json(tmp_json_file)
        assert len(category_keys) == 0


class TestExtractHttpStatusMappings:
    """Tests for extract_http_status_mappings function."""

    def test_extract_mappings(self, tmp_http_codes_file: Path) -> None:
        """Test extraction of HTTP status mappings."""
        code = """
from http import HTTPStatus

HTTP_STATUS_MAP = {
    "error.auth.invalid_credentials": HTTPStatus.UNAUTHORIZED,
    "error.auth.token_expired": HTTPStatus.UNAUTHORIZED,
    "error.database.connection_error": HTTPStatus.INTERNAL_SERVER_ERROR,
}
"""
        tmp_http_codes_file.write_text(code)
        mappings = extract_http_status_mappings(tmp_http_codes_file)
        assert len(mappings) == 3
        assert "error.auth.invalid_credentials" in mappings
        assert "error.auth.token_expired" in mappings
        assert "error.database.connection_error" in mappings

    def test_annotated_assignment(self, tmp_http_codes_file: Path) -> None:
        """Test extraction from annotated assignment."""
        code = """
from http import HTTPStatus

HTTP_STATUS_MAP: dict[str, HTTPStatus] = {
    "error.auth.invalid_credentials": HTTPStatus.UNAUTHORIZED,
}
"""
        tmp_http_codes_file.write_text(code)
        mappings = extract_http_status_mappings(tmp_http_codes_file)
        assert len(mappings) == 1
        assert "error.auth.invalid_credentials" in mappings

    def test_no_http_status_map(self, tmp_http_codes_file: Path) -> None:
        """Test file without HTTP_STATUS_MAP."""
        code = """
OTHER_CONSTANT = "value"
"""
        tmp_http_codes_file.write_text(code)
        mappings = extract_http_status_mappings(tmp_http_codes_file)
        assert len(mappings) == 0

    def test_empty_mapping(self, tmp_http_codes_file: Path) -> None:
        """Test empty HTTP_STATUS_MAP."""
        code = """
HTTP_STATUS_MAP = {}
"""
        tmp_http_codes_file.write_text(code)
        mappings = extract_http_status_mappings(tmp_http_codes_file)
        assert len(mappings) == 0
