"""Tests for check_export_schema script."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from scripts.lint.py.repo.check_export_schema import compare_schemas, generate_schema, main


class TestGenerateSchema:
    """Tests for generate_schema function."""

    def test_generate_schema_success(self) -> None:
        """Test successful schema generation."""
        result = generate_schema()

        # Verify it's valid JSON
        schema = json.loads(result)
        assert isinstance(schema, dict)
        assert "title" in schema
        assert "properties" in schema
        assert "required" in schema

    @patch("filomesa.presentation.schemas.export.ChatPortableDocument")
    def test_generate_schema_model_failure(self, mock_schema: MagicMock) -> None:
        """Test schema generation when model_json_schema fails."""
        mock_schema.model_json_schema.side_effect = Exception("Schema generation error")

        with pytest.raises(SystemExit):
            generate_schema()


class TestCompareSchemas:
    """Tests for compare_schemas function."""

    def test_schemas_match(self, tmp_path: Path) -> None:
        """Test that matching schemas return True."""
        schema_content = {"test": "schema", "version": "1.0"}
        schema_file = tmp_path / "schema.json"
        schema_file.write_text(json.dumps(schema_content, indent=2))

        generated_content = json.dumps(schema_content, indent=2)

        result = compare_schemas(schema_file, generated_content)

        assert result is True

    def test_schemas_mismatch(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """Test that mismatched schemas return False."""
        expected_schema = {"test": "schema", "version": "1.0"}
        generated_schema = {"test": "schema", "version": "2.0"}

        schema_file = tmp_path / "schema.json"
        schema_file.write_text(json.dumps(expected_schema, indent=2))

        generated_content = json.dumps(generated_schema, indent=2)

        result = compare_schemas(schema_file, generated_content)

        assert result is False

        captured = capsys.readouterr()
        assert "Schema mismatch detected!" in captured.out
        assert "breaking change" in captured.out

    def test_schema_file_not_found(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """Test behavior when schema file doesn't exist."""
        schema_file = tmp_path / "nonexistent.json"
        generated_content = '{"test": "schema"}'

        result = compare_schemas(schema_file, generated_content)

        assert result is False

        captured = capsys.readouterr()
        assert "not found" in captured.out

    def test_invalid_json_in_expected(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """Test behavior when expected schema has invalid JSON."""
        schema_file = tmp_path / "schema.json"
        schema_file.write_text("invalid json {")

        generated_content = '{"test": "schema"}'

        result = compare_schemas(schema_file, generated_content)

        assert result is False

        captured = capsys.readouterr()
        assert "Error parsing JSON" in captured.out

    def test_invalid_json_in_generated(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """Test behavior when generated schema has invalid JSON."""
        schema_content = {"test": "schema"}
        schema_file = tmp_path / "schema.json"
        schema_file.write_text(json.dumps(schema_content))

        generated_content = "invalid json {"

        result = compare_schemas(schema_file, generated_content)

        assert result is False

        captured = capsys.readouterr()
        assert "Error parsing JSON" in captured.out

    def test_normalized_comparison(self, tmp_path: Path) -> None:
        """Test that JSON normalization works (formatting differences ignored)."""
        # Different formatting, same content
        expected_schema = {"b": 2, "a": 1}
        generated_schema = {"a": 1, "b": 2}

        schema_file = tmp_path / "schema.json"
        schema_file.write_text(json.dumps(expected_schema, indent=4))

        generated_content = json.dumps(generated_schema, indent=2)

        result = compare_schemas(schema_file, generated_content)

        assert result is True

    def test_mismatch_shows_diff_output(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """Mismatch triggers a unified diff in the output."""
        expected_schema = {"key": "old_value"}
        generated_schema = {"key": "new_value"}

        schema_file = tmp_path / "schema.json"
        schema_file.write_text(json.dumps(expected_schema, indent=2))

        result = compare_schemas(schema_file, json.dumps(generated_schema, indent=2))

        assert result is False
        captured = capsys.readouterr()
        # difflib unified_diff output starts with '---'
        assert "---" in captured.out or "Differences:" in captured.out

    def test_mismatch_difflib_exception_fallback(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """When difflib raises, a fallback message is printed."""
        expected_schema = {"key": "old"}
        generated_schema = {"key": "new"}

        schema_file = tmp_path / "schema.json"
        schema_file.write_text(json.dumps(expected_schema))

        with patch("difflib.unified_diff", side_effect=RuntimeError("boom")):
            result = compare_schemas(schema_file, json.dumps(generated_schema))

        assert result is False
        captured = capsys.readouterr()
        assert "Unable to show detailed diff" in captured.out

    def test_nested_schema_mismatch(self, tmp_path: Path) -> None:
        """Nested object differences are detected."""
        expected = {"root": {"child": {"value": 1}}}
        generated = {"root": {"child": {"value": 2}}}

        schema_file = tmp_path / "schema.json"
        schema_file.write_text(json.dumps(expected))

        result = compare_schemas(schema_file, json.dumps(generated))
        assert result is False

    def test_array_type_mismatch(self, tmp_path: Path) -> None:
        """Array vs scalar type differences are detected."""
        expected = {"items": [1, 2, 3]}
        generated = {"items": [1, 2, 4]}

        schema_file = tmp_path / "schema.json"
        schema_file.write_text(json.dumps(expected))

        result = compare_schemas(schema_file, json.dumps(generated))
        assert result is False


class TestMainFunction:
    """Tests for main() function."""

    def test_main_success_exits_zero(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """main() exits 0 when the schema matches."""
        schema_content = generate_schema()
        schema_file = tmp_path / "session.schema.gen.json"
        schema_file.write_text(schema_content)

        monkeypatch.setattr("sys.argv", ["check_export_schema", "--schema-file", str(schema_file)])

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert "check passed" in captured.out

    def test_main_failure_exits_one(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """main() exits 1 when the schema does not match."""
        schema_file = tmp_path / "session.schema.gen.json"
        schema_file.write_text(json.dumps({"stale": "schema"}))

        monkeypatch.setattr("sys.argv", ["check_export_schema", "--schema-file", str(schema_file)])

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "check failed" in captured.out

    def test_main_requires_schema_file_argument(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """main() exits with an argparse error when --schema-file is omitted."""
        monkeypatch.setattr("sys.argv", ["check_export_schema"])

        with pytest.raises(SystemExit) as exc_info:
            main()

        assert exc_info.value.code == 2

    def test_main_passes_schema_file_argument(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """main() passes the given --schema-file to compare_schemas."""
        monkeypatch.setattr(
            "sys.argv", ["check_export_schema", "--schema-file", "config/schema/session.schema.gen.json"]
        )

        with patch("scripts.lint.py.repo.check_export_schema.compare_schemas", return_value=True) as mock_cmp:
            with pytest.raises(SystemExit) as exc_info:
                main()

        assert exc_info.value.code == 0
        called_path = mock_cmp.call_args[0][0]
        assert called_path == Path("config/schema/session.schema.gen.json")

    def test_main_stdout_blocking_unsupported(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """main() succeeds when stdout.fileno() raises UnsupportedOperation (e.g. piped StringIO)."""
        import io as _io
        import sys

        buffer = _io.StringIO()
        monkeypatch.setattr(sys, "stdout", buffer)
        monkeypatch.setattr("sys.argv", ["check_export_schema", "--schema-file", "unused.json"])

        with (
            patch("scripts.lint.py.repo.check_export_schema.generate_schema", return_value="{}"),
            patch("scripts.lint.py.repo.check_export_schema.compare_schemas", return_value=True),
        ):
            with pytest.raises(SystemExit) as exc_info:
                main()

        assert exc_info.value.code == 0
        assert "check passed" in buffer.getvalue()
