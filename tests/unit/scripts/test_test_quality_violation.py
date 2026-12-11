"""Tests for scripts.packages.test_quality.violation."""

from __future__ import annotations

from pathlib import Path

from scripts.packages.test_quality.violation import Violation


def test_str_formats_as_path_line_column_message() -> None:
    violation = Violation(path=Path("tests/unit/example_test.py"), line=12, column=5, message="assertion is trivial")

    assert str(violation) == "tests/unit/example_test.py:12:5 assertion is trivial"


def test_is_frozen_and_hashable() -> None:
    violation = Violation(path=Path("a.py"), line=1, column=0, message="m")
    other = Violation(path=Path("a.py"), line=1, column=0, message="m")

    assert violation == other
    assert hash(violation) == hash(other)
