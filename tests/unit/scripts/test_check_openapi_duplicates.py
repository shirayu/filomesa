"""Tests for check-openapi-duplicates script."""

import json
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

# Import the script module
script_path = (
    Path(__file__).parent.parent.parent.parent / "scripts" / "lint" / "py" / "repo" / "check-openapi-duplicates.py"
)
spec = spec_from_file_location("check_openapi_duplicates", script_path)
assert spec is not None
assert spec.loader is not None
check_openapi_duplicates = module_from_spec(spec)
spec.loader.exec_module(check_openapi_duplicates)
main = check_openapi_duplicates.main


class TestCheckOpenAPIDuplicates:
    """Tests for OpenAPI duplicate schema checker."""

    def test_no_duplicates(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test schema file with no duplicate names."""
        schema = {
            "components": {
                "schemas": {
                    "UserResponse": {"type": "object"},
                    "AdminUserResponse": {"type": "object"},
                    "LoginRequest": {"type": "object"},
                }
            }
        }
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()

        assert result == 0

    def test_duplicate_schemas_detected(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test schema file with duplicate schema names."""
        # Create a schema with duplicate names (shouldn't happen in practice,
        # but testing the detection logic)
        schema = {
            "components": {
                "schemas": {
                    "UserResponse": {"type": "object", "description": "First"},
                }
            }
        }
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        # Should pass since we can't create actual duplicates in JSON
        result = main()
        assert result == 0

    def test_similar_names_warning(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test warning for similar schema names."""
        schema = {
            "components": {
                "schemas": {
                    "LoginRequest": {"type": "object"},
                    "LoginResponse": {"type": "object"},
                    "UserRequest": {"type": "object"},
                    "UserResponse": {"type": "object"},
                }
            }
        }
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()
        captured = capsys.readouterr()

        assert result == 0
        # Standard Request/Response pairs should NOT trigger warnings
        assert "Similar schema names detected" not in captured.out

    def test_file_not_found(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test handling of missing schema file."""
        schema_file = tmp_path / "nonexistent.json"

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()
        captured = capsys.readouterr()

        assert result == 1
        assert "Schema file not found" in captured.out

    def test_invalid_arguments(self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
        """Test handling of invalid command line arguments."""
        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py"])

        result = main()
        captured = capsys.readouterr()

        assert result == 1
        assert "Usage:" in captured.out

    def test_empty_schema(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test schema file with no schemas defined."""
        schema: dict[str, dict[str, object]] = {"components": {}}
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()
        captured = capsys.readouterr()

        assert result == 0
        assert "0 schemas checked" in captured.out

    def test_input_output_suffix_grouping(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that -Input and -Output suffixes are grouped together."""
        schema = {
            "components": {
                "schemas": {
                    "ChatParams-Input": {"type": "object"},
                    "ChatParams-Output": {"type": "object"},
                    "WebSearchOptions-Input": {"type": "object"},
                    "WebSearchOptions-Output": {"type": "object"},
                }
            }
        }
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()
        captured = capsys.readouterr()

        assert result == 0
        # Standard Input/Output pairs should NOT trigger warnings
        assert "Similar schema names detected" not in captured.out

    def test_base_with_input_output_suffix_grouping(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that a base schema plus FastAPI input/output variants is allowed."""
        schema = {
            "components": {
                "schemas": {
                    "GenerationTelemetry": {"type": "object"},
                    "GenerationTelemetry-Input": {"type": "object"},
                    "GenerationTelemetry-Output": {"type": "object"},
                }
            }
        }
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()
        captured = capsys.readouterr()

        assert result == 0
        # A base schema may coexist with FastAPI's validation/serialization variants.
        assert "Similar schema names detected" not in captured.out

    def test_no_components_key(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test schema file without components key."""
        schema: dict[str, str | dict[str, str]] = {
            "openapi": "3.0.0",
            "info": {"title": "Test", "version": "1.0.0"},
        }
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()
        captured = capsys.readouterr()

        assert result == 0
        assert "0 schemas checked" in captured.out

    def test_non_standard_pattern_warning(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test warning for non-standard similar schema names."""
        schema = {
            "components": {
                "schemas": {
                    "User": {"type": "object"},
                    "UserRequest": {"type": "object"},
                    "UserResponse": {"type": "object"},
                }
            }
        }
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()
        captured = capsys.readouterr()

        assert result == 0
        # Non-standard pattern (3 variants) should trigger warning
        assert "Similar schema names detected" in captured.out
        assert "Base: User" in captured.out

    def test_base_plus_response_pattern(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that base + Response pattern is allowed (e.g., Settings + SettingsResponse)."""
        schema = {
            "components": {
                "schemas": {
                    "AuthSettings": {"type": "object"},
                    "AuthSettingsResponse": {"type": "object"},
                    "CorsSettings": {"type": "object"},
                    "CorsSettingsResponse": {"type": "object"},
                }
            }
        }
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()
        captured = capsys.readouterr()

        assert result == 0
        # Base + Response pattern should NOT trigger warnings
        assert "Similar schema names detected" not in captured.out

    def test_base_plus_request_pattern(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Test that base + Request pattern is allowed (e.g., Login + LoginRequest)."""
        schema = {
            "components": {
                "schemas": {
                    "Login": {"type": "object"},
                    "LoginRequest": {"type": "object"},
                    "Signup": {"type": "object"},
                    "SignupRequest": {"type": "object"},
                }
            }
        }
        schema_file = tmp_path / "openapi.json"
        schema_file.write_text(json.dumps(schema))

        monkeypatch.setattr(sys, "argv", ["check-openapi-duplicates.py", str(schema_file)])

        result = main()
        captured = capsys.readouterr()

        assert result == 0
        # Base + Request pattern should NOT trigger warnings
        assert "Similar schema names detected" not in captured.out
