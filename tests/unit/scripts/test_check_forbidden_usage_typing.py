"""Tests for forbidden typing module usage."""

from pathlib import Path

from scripts.lint.py.architecture.check_forbidden_usage import check_file


class TestForbiddenTypingUsage:
    """Tests for forbidden typing module usage."""

    def test_typing_type_checking_import(self, tmp_python_file: Path) -> None:
        """Test detection of typing.TYPE_CHECKING import."""
        code = """
from typing import TYPE_CHECKING
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.TYPE_CHECKING is forbidden" in violations[0].message
        assert "from __future__ import annotations" in violations[0].message

    def test_typing_anystr_import(self, tmp_python_file: Path) -> None:
        """Test detection of typing.AnyStr import."""
        code = """
from typing import AnyStr
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.AnyStr is forbidden" in violations[0].message

    def test_typing_anystr_attribute(self, tmp_python_file: Path) -> None:
        """Test detection of typing.AnyStr attribute access."""
        code = """
import typing
x: typing.AnyStr
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.AnyStr is forbidden" in violations[0].message

    def test_typing_typeddict_import(self, tmp_python_file: Path) -> None:
        """Test detection of typing.TypedDict import."""
        code = """
from typing import TypedDict
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.TypedDict is forbidden" in violations[0].message
        assert "Pydantic BaseModel" in violations[0].message

    def test_typing_typeddict_attribute(self, tmp_python_file: Path) -> None:
        """Test detection of typing.TypedDict attribute access."""
        code = """
import typing
class MyDict(typing.TypedDict):
    name: str
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 2
        messages = [v.message for v in violations]
        assert any("typing.TypedDict is forbidden" in m for m in messages)

    def test_typing_typeddict_inheritance(self, tmp_python_file: Path) -> None:
        """Test detection of TypedDict inheritance."""
        code = """
from typing import TypedDict

class MyDict(TypedDict):
    name: str
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 2
        messages = [v.message for v in violations]
        assert any("TypedDict is forbidden" in m for m in messages)

    def test_typing_literal_import(self, tmp_python_file: Path) -> None:
        """Test detection of typing.Literal import."""
        code = """
from typing import Literal
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.Literal is forbidden" in violations[0].message
        assert "enum.StrEnum" in violations[0].message

    def test_typing_literal_attribute(self, tmp_python_file: Path) -> None:
        """Test detection of typing.Literal attribute access."""
        code = """
import typing
x: typing.Literal["a", "b"]
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.Literal is forbidden" in violations[0].message

    def test_typing_namedtuple_import(self, tmp_python_file: Path) -> None:
        """Test detection of typing.NamedTuple import."""
        tmp_python_file.write_text("from typing import NamedTuple\n")
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.NamedTuple is forbidden" in violations[0].message
        assert "frozen Pydantic BaseModel" in violations[0].message

    def test_typing_namedtuple_attribute(self, tmp_python_file: Path) -> None:
        """Test detection of typing.NamedTuple attribute access."""
        code = """
import typing
class Point(typing.NamedTuple):
    x: int
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing.NamedTuple is forbidden" in violations[0].message

    def test_typing_extensions_namedtuple_import(self, tmp_python_file: Path) -> None:
        """Test detection of typing_extensions.NamedTuple import."""
        tmp_python_file.write_text("from typing_extensions import NamedTuple\n")
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing_extensions.NamedTuple is forbidden" in violations[0].message

    def test_collections_namedtuple_import(self, tmp_python_file: Path) -> None:
        """Test detection of collections.namedtuple import."""
        tmp_python_file.write_text("from collections import namedtuple\n")
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "collections.namedtuple is forbidden" in violations[0].message

    def test_collections_namedtuple_attribute(self, tmp_python_file: Path) -> None:
        """Test detection of collections.namedtuple attribute access."""
        code = """
import collections
Point = collections.namedtuple("Point", ["x"])
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "collections.namedtuple is forbidden" in violations[0].message


class TestForbiddenTypingExtensionsUsage:
    """Tests for forbidden typing_extensions module usage."""

    def test_typing_extensions_typeddict(self, tmp_python_file: Path) -> None:
        """Test detection of typing_extensions.TypedDict."""
        code = """
from typing_extensions import TypedDict
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing_extensions.TypedDict is forbidden" in violations[0].message

    def test_typing_extensions_self(self, tmp_python_file: Path) -> None:
        """Test detection of typing_extensions.Self."""
        code = """
from typing_extensions import Self
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing_extensions.Self is forbidden" in violations[0].message
        assert "typing.Self" in violations[0].message

    def test_typing_extensions_never(self, tmp_python_file: Path) -> None:
        """Test detection of typing_extensions.Never."""
        code = """
from typing_extensions import Never
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing_extensions.Never is forbidden" in violations[0].message

    def test_typing_extensions_literal_string(self, tmp_python_file: Path) -> None:
        """Test detection of typing_extensions.LiteralString."""
        code = """
from typing_extensions import LiteralString
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing_extensions.LiteralString is forbidden" in violations[0].message

    def test_typing_extensions_override(self, tmp_python_file: Path) -> None:
        """Test detection of typing_extensions.override."""
        code = """
from typing_extensions import override
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing_extensions.override is forbidden" in violations[0].message

    def test_typing_extensions_literal(self, tmp_python_file: Path) -> None:
        """Test detection of typing_extensions.Literal."""
        code = """
from typing_extensions import Literal
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "typing_extensions.Literal is forbidden" in violations[0].message
