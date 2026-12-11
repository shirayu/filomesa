"""Validator-specific tests for error code synchronization."""

import json
from pathlib import Path
from typing import Any

import pytest

from scripts.lint.py.contracts.check_error_codes import (
    check_error_category_sync,
    check_http_status_mapping_sync,
    check_localization_sync,
)


class TestCheckHttpStatusMappingSync:
    """Tests for check_http_status_mapping_sync function."""

    def test_missing_http_mappings_reported(
        self,
        tmp_codes_file: Path,
        tmp_http_codes_file: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Missing HTTP mappings should raise an error flag."""
        tmp_codes_file.write_text(
            """
class SomeErrorCode:
    REQUIRED = "error.test.required"
    OPTIONAL = "error.test.optional"
"""
        )
        tmp_http_codes_file.write_text(
            """
HTTP_STATUS_MAP = {
    "error.test.required": 400,
}
"""
        )

        result = check_http_status_mapping_sync(tmp_codes_file, tmp_http_codes_file)
        assert result is True
        out = capsys.readouterr().out
        assert "Missing HTTP status mappings" in out
        assert "error.test.optional" in out

    def test_unused_http_mappings_warn_only(
        self,
        tmp_codes_file: Path,
        tmp_http_codes_file: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Unused mappings should emit warnings without failing."""
        tmp_codes_file.write_text(
            """
class SomeErrorCode:
    REQUIRED = "error.test.required"
"""
        )
        tmp_http_codes_file.write_text(
            """
HTTP_STATUS_MAP = {
    "error.test.required": 400,
    "error.test.unused": 400,
}
"""
        )

        result = check_http_status_mapping_sync(tmp_codes_file, tmp_http_codes_file)
        assert result is False
        out = capsys.readouterr().out
        assert "Warning: Unused HTTP status mappings" in out
        assert "error.test.unused" in out
        assert "These mappings may need to be removed" in out

    def test_all_http_mappings_in_sync(
        self,
        tmp_codes_file: Path,
        tmp_http_codes_file: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Happy path should report success."""
        tmp_codes_file.write_text(
            """
class SomeErrorCode:
    REQUIRED = "error.test.required"
"""
        )
        tmp_http_codes_file.write_text(
            """
HTTP_STATUS_MAP = {
    "error.test.required": 400,
}
"""
        )

        result = check_http_status_mapping_sync(tmp_codes_file, tmp_http_codes_file)
        assert result is False
        assert "HTTP status code mapping synchronization check passed" in capsys.readouterr().out


class TestCheckErrorCategorySync:
    """Tests for check_error_category_sync function."""

    def test_missing_error_categories_reported(
        self,
        tmp_path: Path,
        tmp_codes_file: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Missing categories in JSON should be reported."""
        tmp_codes_file.write_text(
            """
class ErrorCategory:
    AUTH = "auth"
    CHAT = "chat"
"""
        )
        locales_dir = tmp_path / "locales"
        error_dir = locales_dir / "en"
        error_dir.mkdir(parents=True)
        (error_dir / "error.json").write_text(json.dumps({"auth": {}}))

        result = check_error_category_sync(tmp_codes_file, locales_dir)
        assert result is True
        out = capsys.readouterr().out
        assert "Missing error category keys" in out
        assert "error.chat" in out

    def test_unexpected_error_categories_warn_only(
        self,
        tmp_path: Path,
        tmp_codes_file: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Unexpected categories should emit warnings without failing."""
        tmp_codes_file.write_text(
            """
class ErrorCategory:
    AUTH = "auth"
"""
        )
        locales_dir = tmp_path / "locales"
        error_dir = locales_dir / "en"
        error_dir.mkdir(parents=True)
        (error_dir / "error.json").write_text(json.dumps({"auth": {}, "database": {}}))

        result = check_error_category_sync(tmp_codes_file, locales_dir)
        assert result is False
        out = capsys.readouterr().out
        assert "Warning: Unexpected error category keys" in out
        assert "error.database" in out
        assert "These categories may need to be added" in out


class TestCheckLocalizationSync:
    """Tests for check_localization_sync function."""

    def test_missing_and_unused_error_keys_reported(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Missing keys should mark errors while unused keys trigger warnings."""
        python_codes = {"error.auth.invalidCredentials", "error.chat.sessionNotFound"}
        error_json = tmp_path / "error.json"
        error_json.write_text(
            json.dumps(
                {
                    "auth": {
                        "invalidCredentials": "Invalid",
                        "unusedKey": "Unused",
                    },
                    "chat": {
                        "otherKey": "Other",
                    },
                }
            )
        )

        result = check_localization_sync(python_codes, [error_json], remove_unused=False)
        assert result is True
        out = capsys.readouterr().out
        assert "Missing error codes" in out
        assert "error.chat.sessionNotFound" in out
        assert "Unused error codes" in out
        assert "error.chat.otherKey" in out
        assert "Use --remove-unused" in out

    def test_remove_unused_keys_when_flag_enabled(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Unused keys should be removed when --remove-unused is enabled."""
        python_codes = {"error.auth.validKey"}
        error_json = tmp_path / "error.json"
        error_json.write_text(json.dumps({"auth": {"validKey": "Valid", "unusedKey": "Unused"}}))

        called: dict[str, Any] = {}

        def fake_remove(json_file: Path, unused_keys: set[str]) -> None:
            called["json_file"] = json_file
            called["unused_keys"] = unused_keys

        monkeypatch.setattr("scripts.packages.error_code_checker.validators.remove_unused_keys_from_json", fake_remove)

        result = check_localization_sync(python_codes, [error_json], remove_unused=True)
        assert result is False
        assert called["json_file"] == error_json
        assert called["unused_keys"] == {"error.auth.unusedKey"}
        out = capsys.readouterr().out
        assert "Removing unused error codes" in out
