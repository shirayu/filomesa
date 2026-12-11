"""Tests for helper functions, valid code, and edge cases."""

import ast
from pathlib import Path

from scripts.lint.py.architecture.check_forbidden_usage import (
    ForbiddenUsageVisitor,
    Violation,
    check_file,
    check_forbidden_usage,
    is_test_or_script_file,
    iter_python_files,
)
from scripts.lint.py.architecture.check_forbidden_usage.comment_checker import check_inline_ignore_comments


class TestValidCode:
    """Tests for valid code without violations."""

    def test_valid_imports(self, tmp_python_file: Path) -> None:
        """Test that valid imports are not flagged."""
        code = """
from typing import Protocol
from pathlib import Path
from collections.abc import Mapping
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 0

    def test_valid_class_definition(self, tmp_python_file: Path) -> None:
        """Test that valid class definitions are not flagged."""
        code = """
from typing import Protocol

class MyInterface(Protocol):
    def method(self) -> None:
        ...  # pragma: no cover
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 0

    def test_valid_pydantic_model(self, tmp_python_file: Path) -> None:
        """Test that Pydantic models are not flagged."""
        code = """
from pydantic import BaseModel

class MyModel(BaseModel):
    name: str
    age: int
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 0


class TestHelperFunctions:
    """Tests for helper functions."""

    def test_is_test_or_script_file_with_test_prefix(self) -> None:
        """Test detection of test files with test_ prefix."""
        path = Path("test_example.py")
        assert is_test_or_script_file(path) is True

    def test_is_test_or_script_file_with_tests_dir(self) -> None:
        """Test detection of files in tests directory."""
        path = Path("tests/unit/test_example.py")
        assert is_test_or_script_file(path) is True

    def test_is_test_or_script_file_with_scripts_dir(self) -> None:
        """Test detection of files in scripts directory."""
        path = Path("scripts/lint/py/architecture/check_forbidden_usage.py")
        assert is_test_or_script_file(path) is True

    def test_is_test_or_script_file_regular_file(self) -> None:
        """Test that regular source files are not marked as test/script."""
        path = Path("src/module.py")
        assert is_test_or_script_file(path) is False

    def test_iter_python_files_single_file(self, tmp_path: Path) -> None:
        """Test iteration over a single Python file."""
        py_file = tmp_path / "example.py"
        py_file.write_text("# Python file")
        files = list(iter_python_files(py_file))
        assert len(files) == 1
        assert files[0] == py_file

    def test_iter_python_files_directory(self, tmp_path: Path) -> None:
        """Test iteration over a directory."""
        (tmp_path / "file1.py").write_text("# File 1")
        (tmp_path / "file2.py").write_text("# File 2")
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        (subdir / "file3.py").write_text("# File 3")

        files = list(iter_python_files(tmp_path))
        assert len(files) == 3
        assert all(f.suffix == ".py" for f in files)

    def test_iter_python_files_non_python_excluded(self, tmp_path: Path) -> None:
        """Test that non-Python files are excluded."""
        (tmp_path / "file.py").write_text("# Python")
        (tmp_path / "file.txt").write_text("# Text")
        (tmp_path / "README.md").write_text("# Markdown")

        files = list(iter_python_files(tmp_path))
        assert len(files) == 1
        assert files[0].name == "file.py"


class TestFileHandling:
    """Tests for file handling edge cases."""

    def test_check_file_unicode_decode_error(self, tmp_path: Path) -> None:
        """Test handling of files with encoding issues."""
        bad_file = tmp_path / "bad.py"
        bad_file.write_bytes(b"\xff\xfe")
        violations = check_file(bad_file)
        assert len(violations) == 1
        assert "unable to decode file" in violations[0].message

    def test_check_forbidden_usage_with_ast(self, tmp_python_file: Path) -> None:
        """Test check_forbidden_usage with AST directly."""
        code = """
from typing import AnyStr
"""
        tree = ast.parse(code)
        violations = check_forbidden_usage(tmp_python_file, tree)
        assert len(violations) == 1
        assert "typing.AnyStr is forbidden" in violations[0].message


class TestInlineIgnoreComments:
    """Tests for inline suppression metadata enforcement."""

    def test_pyright_ignore_requires_specific_diagnostic(self, tmp_python_file: Path) -> None:
        directive = "pyright:" + " ignore"
        code = f"value = call(thing  # {directive}\n)\n"
        tree = ast.parse(code, type_comments=True)

        violations = check_inline_ignore_comments(tmp_python_file, code, tree)

        assert len(violations) == 1
        assert violations[0].lineno == 1
        assert directive + " must target a specific diagnostic" in violations[0].message

    def test_pyright_ignore_requires_reason_after_diagnostic(self, tmp_python_file: Path) -> None:
        directive = "pyright:" + " ignore"
        code = f"value = call(thing  # {directive}[reportUnknownArgumentType]\n)\n"
        tree = ast.parse(code, type_comments=True)

        violations = check_inline_ignore_comments(tmp_python_file, code, tree)

        assert len(violations) == 1
        assert directive + " must include a justification comment" in violations[0].message

    def test_valid_pyright_ignore_inside_multiline_statement_is_accepted(self, tmp_python_file: Path) -> None:
        directive = "pyright:" + " ignore"
        code = f"""
value = call(
    thing  # {directive}[reportUnknownArgumentType]  # third-party stub gap
)
"""
        tree = ast.parse(code, type_comments=True)

        violations = check_inline_ignore_comments(tmp_python_file, code, tree)

        assert violations == []

    def test_type_ignore_inside_multiline_statement_is_forbidden(self, tmp_python_file: Path) -> None:
        directive = "type:" + " ignore"
        code = f"""
value = call(
    thing  # {directive}[arg-type]
)
"""
        tree = ast.parse(code, type_comments=True)

        violations = check_inline_ignore_comments(tmp_python_file, code, tree)

        assert len(violations) == 1
        assert violations[0].lineno == 3
        assert directive + " is forbidden" in violations[0].message

    def test_multiline_ignore_after_unicode_keeps_ast_byte_column(self, tmp_python_file: Path) -> None:
        directive = "pyright:" + " ignore"
        code = f"value = call(\n    label = '日本語',  # {directive}\n)\n"  # character: ignore
        tree = ast.parse(code, type_comments=True)

        violations = check_inline_ignore_comments(tmp_python_file, code, tree)

        assert len(violations) == 1
        assert violations[0].lineno == 2
        assert violations[0].col_offset == 20
        assert "must target a specific diagnostic" in violations[0].message


class TestViolationFormatting:
    """Tests for Violation formatting."""

    def test_violation_str_formatting(self) -> None:
        """Test Violation string representation."""
        violation = Violation(
            path=Path("src/module.py"),
            lineno=10,
            col_offset=4,
            message="Test violation message",
        )
        result = str(violation)
        assert "src/module.py:10:5" in result
        assert "Test violation message" in result


class TestAliasHandling:
    """Tests for import alias handling."""

    def test_typing_module_alias(self, tmp_python_file: Path) -> None:
        """Test detection with module alias."""
        code = """
import typing as t
x: t.AnyStr
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.AnyStr is forbidden" in violations[0].message

    def test_typing_extensions_module_alias(self, tmp_python_file: Path) -> None:
        """Test detection with typing_extensions alias."""
        code = """
import typing_extensions as te
from te import Self
"""
        # Note: This specific case might not be detected due to AST limitations
        # but we test the visitor's alias tracking capability
        tmp_python_file.write_text(code)
        tree = ast.parse(tmp_python_file.read_text())
        visitor = ForbiddenUsageVisitor(tmp_python_file)
        visitor.visit(tree)
        # Alias tracking is set up
        assert "typing_extensions" in visitor.typing_extensions_module_aliases

    def test_os_module_alias(self, tmp_python_file: Path) -> None:
        """Test detection with os module alias."""
        code = """
import os as operating_system
x = operating_system.path.join("a", "b")
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "os.path is forbidden" in violations[0].message

    def test_collections_module_alias(self, tmp_python_file: Path) -> None:
        """Test detection with collections module alias."""
        code = """
import collections as coll
x: coll.Mapping
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "collections.Mapping is forbidden" in violations[0].message
