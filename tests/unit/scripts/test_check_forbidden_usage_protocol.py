"""Tests for Protocol method pragma enforcement."""

from pathlib import Path

from scripts.lint.py.architecture.check_forbidden_usage import check_file


class TestProtocolMethodPragma:
    """Tests for Protocol method pragma no cover enforcement."""

    def test_protocol_method_without_pragma(self, tmp_python_file: Path) -> None:
        """Test detection of Protocol method without pragma comment."""
        code = """
from typing import Protocol

class MyProtocol(Protocol):
    def method(self) -> None:
        ...
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "Protocol method with ... must have '# pragma: no cover'" in violations[0].message

    def test_protocol_method_with_pragma(self, tmp_python_file: Path) -> None:
        """Test Protocol method with pragma comment passes."""
        code = """
from typing import Protocol

class MyProtocol(Protocol):
    def method(self) -> None:
        ...  # pragma: no cover
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 0

    def test_protocol_async_method_without_pragma(self, tmp_python_file: Path) -> None:
        """Test detection of async Protocol method without pragma comment."""
        code = """
from typing import Protocol

class MyProtocol(Protocol):
    async def async_method(self) -> None:
        ...
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "Protocol method with ... must have '# pragma: no cover'" in violations[0].message

    def test_protocol_async_method_with_pragma(self, tmp_python_file: Path) -> None:
        """Test async Protocol method with pragma comment passes."""
        code = """
from typing import Protocol

class MyProtocol(Protocol):
    async def async_method(self) -> None:
        ...  # pragma: no cover
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 0

    def test_protocol_multiple_methods(self, tmp_python_file: Path) -> None:
        """Test multiple Protocol methods."""
        code = """
from typing import Protocol

class MyProtocol(Protocol):
    def method1(self) -> None:
        ...  # pragma: no cover

    def method2(self) -> None:
        ...

    async def method3(self) -> None:
        ...  # pragma: no cover
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert violations[0].lineno == 9

    def test_non_protocol_class_not_checked(self, tmp_python_file: Path) -> None:
        """Test non-Protocol class methods are not checked."""
        code = """
class RegularClass:
    def method(self) -> None:
        ...
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 0

    def test_protocol_method_with_implementation(self, tmp_python_file: Path) -> None:
        """Test Protocol method with actual implementation is not checked."""
        code = """
from typing import Protocol

class MyProtocol(Protocol):
    def method(self) -> None:
        print("default implementation")
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        # Should have a print violation but not pragma violation
        assert len(violations) == 1
        assert "print() is forbidden" in violations[0].message

    def test_protocol_aliased_import(self, tmp_python_file: Path) -> None:
        """Test Protocol with aliased import."""
        code = """
from typing import Protocol as P

class MyProtocol(P):
    def method(self) -> None:
        ...
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "Protocol method with ... must have '# pragma: no cover'" in violations[0].message

    def test_protocol_init_without_pragma(self, tmp_python_file: Path) -> None:
        """Test Protocol __init__ method without pragma."""
        code = """
from typing import Protocol

class MyProtocol(Protocol):
    def __init__(self, value: int) -> None: ...
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 1
        assert "Protocol method with ... must have '# pragma: no cover'" in violations[0].message

    def test_protocol_init_with_pragma(self, tmp_python_file: Path) -> None:
        """Test Protocol __init__ method with pragma."""
        code = """
from typing import Protocol

class MyProtocol(Protocol):
    def __init__(self, value: int) -> None:
        ...  # pragma: no cover
"""
        tmp_python_file.write_text(code)
        violations = check_file(tmp_python_file)
        assert len(violations) == 0
