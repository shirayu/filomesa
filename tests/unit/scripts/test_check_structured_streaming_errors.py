"""Tests for scripts.check_structured_streaming_errors."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from scripts.lint.py.providers import check_structured_streaming_errors
from scripts.lint.py.providers.check_structured_streaming_errors import (
    _call_name,
    _contains_forbidden_yield_string,
    _is_str_of_name,
    check_file,
)


def test_check_file_reports_str_exception_in_format_stream_error(tmp_path: Path) -> None:
    path = tmp_path / "streaming_handler.py"
    path.write_text(
        """
def broken():
    try:
        boom()
    except Exception as e:
        return _format_stream_error(str(e), "streaming_error")
""".strip(),
        encoding="utf-8",
    )

    violations = check_structured_streaming_errors.check_file(path)

    assert len(violations) == 1
    assert "must not use str(exception)" in violations[0].message


def test_check_file_reports_str_exception_in_streaming_error_detail(tmp_path: Path) -> None:
    path = tmp_path / "streaming_handler.py"
    path.write_text(
        """
def broken():
    try:
        boom()
    except Exception as exc:
        return StreamingErrorDetail(detail=str(exc), type="streaming_error")
""".strip(),
        encoding="utf-8",
    )

    violations = check_structured_streaming_errors.check_file(path)

    assert len(violations) == 1
    assert violations[0].line == 5


def test_check_file_allows_structured_error_fields(tmp_path: Path) -> None:
    path = tmp_path / "streaming_handler.py"
    path.write_text(
        """
def ok(app_error):
    try:
        boom()
    except Exception as exc:
        return _format_stream_error(app_error, "streaming_error")
""".strip(),
        encoding="utf-8",
    )

    violations = check_structured_streaming_errors.check_file(path)

    assert violations == []


def test_check_file_allows_shared_error_response_builder(tmp_path: Path) -> None:
    path = tmp_path / "streaming_handler.py"
    path.write_text(
        """
def ok(app_error):
    try:
        boom()
    except Exception as exc:
        return StreamingErrorDetail.from_exception(app_error, StreamingErrorType.STREAMING_ERROR)
""".strip(),
        encoding="utf-8",
    )

    violations = check_structured_streaming_errors.check_file(path)

    assert violations == []


# ---------- _is_str_of_name ----------


def test_is_str_of_name_true() -> None:
    node = ast.parse("str(exc)", mode="eval").body
    assert _is_str_of_name(node, "exc") is True


def test_is_str_of_name_wrong_var() -> None:
    node = ast.parse("str(other)", mode="eval").body
    assert _is_str_of_name(node, "exc") is False


def test_is_str_of_name_not_str_call() -> None:
    node = ast.parse("repr(exc)", mode="eval").body
    assert _is_str_of_name(node, "exc") is False


def test_is_str_of_name_not_a_call() -> None:
    node = ast.parse("exc", mode="eval").body
    assert _is_str_of_name(node, "exc") is False


def test_is_str_of_name_too_many_args() -> None:
    node = ast.parse("str(exc, extra)", mode="eval").body
    assert _is_str_of_name(node, "exc") is False


# ---------- _call_name ----------


def test_call_name_simple_name() -> None:
    node = ast.parse("foo()", mode="eval").body
    assert isinstance(node, ast.Call)
    assert _call_name(node) == "foo"


def test_call_name_attribute() -> None:
    node = ast.parse("obj.method()", mode="eval").body
    assert isinstance(node, ast.Call)
    assert _call_name(node) == "method"


def test_call_name_complex_returns_none() -> None:
    # subscript call: obj[0]() — func is a Subscript, not Name or Attribute
    node = ast.parse("obj[0]()", mode="eval").body
    assert isinstance(node, ast.Call)
    assert _call_name(node) is None


# ---------- _contains_forbidden_yield_string ----------


def test_contains_forbidden_yield_finish_reason_stop() -> None:
    tree = ast.parse('yield \'{"finish_reason": "stop"}\'')
    expr = tree.body[0]
    assert isinstance(expr, ast.Expr)
    assert _contains_forbidden_yield_string(expr) is True


def test_contains_forbidden_yield_plain_string() -> None:
    tree = ast.parse('yield "other string"')
    expr = tree.body[0]
    assert isinstance(expr, ast.Expr)
    assert _contains_forbidden_yield_string(expr) is False


def test_contains_forbidden_yield_non_yield_expr() -> None:
    expr_node = ast.Expr(value=ast.Constant(value="no yield here"))
    assert _contains_forbidden_yield_string(expr_node) is False


def test_contains_forbidden_yield_non_constant_value() -> None:
    # yield some_var — value is a Name, not Constant
    tree = ast.parse("yield some_var")
    expr = tree.body[0]
    assert isinstance(expr, ast.Expr)
    assert _contains_forbidden_yield_string(expr) is False


# ---------- _Visitor edge cases ----------


def test_visitor_except_handler_without_name(tmp_path: Path) -> None:
    """except block without 'as <name>' does not crash and visits body."""
    path = tmp_path / "handler.py"
    path.write_text(
        """
def handler():
    try:
        pass
    except Exception:
        x = 1
""".strip(),
        encoding="utf-8",
    )
    violations = check_file(path)
    assert violations == []


def test_visitor_build_final_metadata_inside_except(tmp_path: Path) -> None:
    """build_final_metadata inside an except block is flagged."""
    path = tmp_path / "handler.py"
    path.write_text(
        """
def handler():
    try:
        pass
    except Exception as e:
        build_final_metadata()
""".strip(),
        encoding="utf-8",
    )
    violations = check_file(path)
    assert len(violations) == 1
    assert "build_final_metadata" in violations[0].message
    assert "must not be called" in violations[0].message


def test_visitor_build_final_metadata_outside_except(tmp_path: Path) -> None:
    """build_final_metadata outside an except block is allowed."""
    path = tmp_path / "handler.py"
    path.write_text(
        """
def handler():
    build_final_metadata()
""".strip(),
        encoding="utf-8",
    )
    violations = check_file(path)
    assert violations == []


def test_visitor_forbidden_yield_string_in_except(tmp_path: Path) -> None:
    """Yielding a forbidden finish_reason string inside except is flagged."""
    path = tmp_path / "handler.py"
    path.write_text(
        """
def handler():
    try:
        pass
    except Exception as e:
        yield '{"finish_reason": "stop"}'
""".strip(),
        encoding="utf-8",
    )
    violations = check_file(path)
    assert len(violations) == 1
    assert "finish_reason" in violations[0].message


def test_visitor_multiple_violations_in_one_file(tmp_path: Path) -> None:
    """Multiple violations in one file are all reported."""
    path = tmp_path / "handler.py"
    path.write_text(
        """
def f1():
    try:
        pass
    except Exception as e:
        return _format_stream_error(str(e), "t")

def f2():
    try:
        pass
    except Exception as exc:
        return StreamingErrorDetail(detail=str(exc), type="t")
""".strip(),
        encoding="utf-8",
    )
    violations = check_file(path)
    assert len(violations) == 2


def test_visitor_str_exception_keyword_arg_other_name(tmp_path: Path) -> None:
    """str(other_var) passed as detail= keyword is not flagged."""
    path = tmp_path / "handler.py"
    path.write_text(
        """
def ok():
    try:
        pass
    except Exception as exc:
        return StreamingErrorDetail(detail=str(other_var), type="t")
""".strip(),
        encoding="utf-8",
    )
    violations = check_file(path)
    assert violations == []


# ---------- check_file error handling ----------


def test_check_file_os_error(tmp_path: Path) -> None:
    """check_file returns a single violation for unreadable files."""
    missing = tmp_path / "no_such_file.py"
    violations = check_file(missing)
    assert len(violations) == 1
    assert "failed to inspect file" in violations[0].message


def test_check_file_syntax_error(tmp_path: Path) -> None:
    """check_file returns a violation for files with syntax errors."""
    path = tmp_path / "broken.py"
    path.write_text("def (bad syntax:", encoding="utf-8")
    violations = check_file(path)
    assert len(violations) == 1
    assert "failed to inspect file" in violations[0].message


# ---------- main() ----------


def test_main_returns_zero_when_no_violations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """main() returns 0 when target files have no violations."""
    clean_file = tmp_path / "streaming_handler.py"
    clean_file.write_text("def ok(): pass\n", encoding="utf-8")

    import scripts.lint.py.providers.check_structured_streaming_errors as mod

    fake_targets = (Path("streaming_handler.py"),)
    monkeypatch.setattr(mod, "TARGET_FILES", fake_targets)
    monkeypatch.setattr(mod, "__file__", str(tmp_path / "scripts" / "check.py"))

    result = mod.main()
    assert result == 0


def test_main_returns_one_when_violations_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """main() returns 1 and prints violations."""
    bad_file = tmp_path / "streaming_handler.py"
    bad_file.write_text(
        """
def broken():
    try:
        pass
    except Exception as e:
        return _format_stream_error(str(e), "t")
""".strip(),
        encoding="utf-8",
    )

    import scripts.lint.py.providers.check_structured_streaming_errors as mod

    fake_targets = (Path("streaming_handler.py"),)
    monkeypatch.setattr(mod, "TARGET_FILES", fake_targets)
    monkeypatch.setattr(mod, "__file__", str(tmp_path / "scripts" / "check.py"))

    result = mod.main()
    assert result == 1
    captured = capsys.readouterr()
    assert "must not use str(exception)" in captured.out
