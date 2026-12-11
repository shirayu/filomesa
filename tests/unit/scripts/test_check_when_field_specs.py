"""Tests for workflow when-field string contract lint."""

from pathlib import Path
from textwrap import dedent

import pytest

from scripts.lint.py.contracts import check_when_field_specs
from scripts.lint.py.contracts.check_when_field_specs import check_file


def _write_source(tmp_path: Path, source: str) -> Path:
    path = tmp_path / "workflow_when_fields.py"
    path.write_text(dedent(source), encoding="utf-8")
    return path


def _messages(tmp_path: Path, source: str) -> list[str]:
    return [violation.message for violation in check_file(_write_source(tmp_path, source))]


def test_literal_values_tuple_is_rejected(tmp_path: Path) -> None:
    assert _messages(tmp_path, 'FOO_VALUES = ("a", "b")') == [
        "FOO_VALUES is a literal string tuple; derive it from a StrEnum via _enum_values(...) instead."
    ]


def test_enum_values_call_is_accepted(tmp_path: Path) -> None:
    assert _messages(tmp_path, "FOO_VALUES = _enum_values(Foo)") == []


def test_non_values_and_non_string_tuples_are_ignored(tmp_path: Path) -> None:
    assert (
        _messages(
            tmp_path,
            """
        FOO_CHOICES = ("a", "b")
        BAR_VALUES = (1, 2)
        """,
        )
        == []
    )


def test_multiple_assignment_reports_only_values_target(tmp_path: Path) -> None:
    violations = check_file(_write_source(tmp_path, 'OTHER = FOO_VALUES = ("a", "b")'))

    assert len(violations) == 1
    assert violations[0].line == 1
    assert violations[0].column == 0
    assert violations[0].message.startswith("FOO_VALUES is a literal string tuple")


def test_parse_failure_is_returned_as_violation(tmp_path: Path) -> None:
    path = _write_source(tmp_path, "BROKEN = (")

    violations = check_file(path)

    assert len(violations) == 1
    assert violations[0].path == path
    assert violations[0].line == 1
    assert violations[0].column == 0
    assert violations[0].message.startswith("failed to parse file:")


def test_run_check_reports_missing_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script_path = tmp_path / "scripts" / "lint" / "py" / "contracts" / "check_when_field_specs.py"
    monkeypatch.setattr(check_when_field_specs, "__file__", str(script_path))
    monkeypatch.setattr(check_when_field_specs, "TARGET_FILE", Path("missing.py"))

    violations = check_when_field_specs.run_check()

    assert len(violations) == 1
    assert violations[0].path == tmp_path / "missing.py"
    assert violations[0].message == "target file not found"
