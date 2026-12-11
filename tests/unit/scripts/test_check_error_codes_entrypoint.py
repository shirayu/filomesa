"""Tests for check_error_codes run_check/main entrypoint structure and helpers."""

import json
import sys
from pathlib import Path

import pytest

from scripts.lint.py.contracts.check_error_codes import (
    _filter_error_json_files,
    _load_localization_files,
    _report_prefix_violations,
    main,
    run_check,
)
from scripts.packages.error_code_checker.models import ErrorCodePrefixViolation, ErrorCodeValue


class TestLoadLocalizationFiles:
    """Tests for _load_localization_files helper."""

    def test_missing_locales_dir_returns_issue(self, tmp_path: Path) -> None:
        """Ensure missing locales directory is reported without exiting."""
        missing_dir = tmp_path / "locales"
        resolved_dir, json_files, issues = _load_localization_files(missing_dir)
        assert resolved_dir == missing_dir
        assert json_files == []
        assert issues == [f"Error: {missing_dir} not found"]

    def test_no_json_files_returns_issue(self, tmp_path: Path) -> None:
        """Ensure lack of JSON files is reported without exiting."""
        locales_dir = tmp_path / "locales"
        locales_dir.mkdir()
        resolved_dir, json_files, issues = _load_localization_files(locales_dir)
        assert resolved_dir == locales_dir
        assert json_files == []
        assert issues == [f"Error: No JSON files found in {locales_dir}"]


class TestFilterErrorJsonFiles:
    """Tests for _filter_error_json_files helper."""

    def test_missing_error_json_files(self, tmp_path: Path) -> None:
        """Ensure missing error.json is reported without exiting."""
        locales_dir = tmp_path / "locales"
        locales_dir.mkdir()
        dummy_json = locales_dir / "en.json"
        dummy_json.write_text("{}")

        error_json_files, issues = _filter_error_json_files([dummy_json], locales_dir)
        assert error_json_files == []
        assert issues == [f"Error: No error.json files found in {locales_dir}"]


class TestRunCheck:
    """Tests for run_check()."""

    def test_missing_error_json_returns_failure_without_exiting(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """run_check is callable from tests even when localization input is invalid."""
        codes_file = tmp_path / "codes.py"
        http_codes_file = tmp_path / "http_codes.py"
        locales_dir = tmp_path / "locales"
        locales_dir.mkdir()
        (locales_dir / "en.json").write_text("{}")
        codes_file.write_text("")
        http_codes_file.write_text("HTTP_STATUS_MAP = {}\n")

        assert run_check(codes_file, locales_dir, http_codes_file) is True
        assert f"Error: No error.json files found in {locales_dir}" in capsys.readouterr().out


class TestReportPrefixViolations:
    """Tests for _report_prefix_violations helper."""

    def test_reports_violations(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Ensure violations are formatted and reported."""
        violation = ErrorCodePrefixViolation(
            class_name="AuthErrorCode",
            expected_prefix="error.auth.",
            category_value="auth",
            inconsistent_values=[
                ErrorCodeValue(name="INVALID", value="error.database.invalid", line=42),
            ],
        )

        def fake_check(_: Path) -> list[ErrorCodePrefixViolation]:
            return [violation]

        monkeypatch.setattr(
            "scripts.lint.py.contracts.check_error_codes.check_error_code_prefix_consistency", fake_check
        )

        result = _report_prefix_violations(tmp_path / "codes.py")
        assert result is True
        out = capsys.readouterr().out
        assert "prefix inconsistencies found" in out
        assert "AuthErrorCode" in out
        assert "error.database.invalid" in out
        assert "Line 42" in out


class TestMainFunction:
    """Integration-like tests for main()."""

    def test_main_happy_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Ensure main completes successfully when everything is in sync."""
        codes_file = tmp_path / "codes.py"
        http_codes_file = tmp_path / "http_codes.py"
        locales_dir = tmp_path / "locales"
        error_dir = locales_dir / "en"
        error_dir.mkdir(parents=True)
        error_json = error_dir / "error.json"

        codes_file.write_text(
            """
class ErrorCategory:
    TEST = "test"

class CategorizedErrorCode:
    pass

class TestErrorCode(CategorizedErrorCode):
    _category = ErrorCategory.TEST
    SAMPLE = "error.test.sample"
"""
        )

        http_codes_file.write_text(
            """
from http import HTTPStatus

HTTP_STATUS_MAP = {
    "error.test.sample": HTTPStatus.BAD_REQUEST,
}
"""
        )

        error_json.write_text(json.dumps({"test": {"sample": "Sample error"}}))

        monkeypatch.setattr(
            sys,
            "argv",
            [
                "check_error_codes.py",
                "--codes-file",
                str(codes_file),
                "--locales-dir",
                str(locales_dir),
                "--http-codes-file",
                str(http_codes_file),
            ],
        )

        main()
        out = capsys.readouterr().out
        assert "✅ Error code synchronization check passed!" in out

    def test_main_failure_path_with_remove_unused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Ensure main exits with failure when HTTP mappings are missing and --remove-unused is set."""
        codes_file = tmp_path / "codes.py"
        http_codes_file = tmp_path / "http_codes.py"
        locales_dir = tmp_path / "locales"
        error_dir = locales_dir / "en"
        error_dir.mkdir(parents=True)
        error_json = error_dir / "error.json"

        codes_file.write_text(
            """
class ErrorCategory:
    TEST = "test"

class CategorizedErrorCode:
    pass

class TestErrorCode(CategorizedErrorCode):
    _category = ErrorCategory.TEST
    SAMPLE = "error.test.sample"
"""
        )

        http_codes_file.write_text(
            """
HTTP_STATUS_MAP = {}
"""
        )

        error_json.write_text(json.dumps({"test": {"sample": "Sample error", "unused": "Unused error"}}))

        monkeypatch.setattr(
            sys,
            "argv",
            [
                "check_error_codes.py",
                "--codes-file",
                str(codes_file),
                "--locales-dir",
                str(locales_dir),
                "--http-codes-file",
                str(http_codes_file),
                "--remove-unused",
            ],
        )

        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 1

        out = capsys.readouterr().out
        assert "Removing unused error codes" in out
        assert "Missing HTTP status mappings" in out
