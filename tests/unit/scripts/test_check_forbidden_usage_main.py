"""Tests covering the main branches of scripts.lint.py.architecture.check_forbidden_usage._main."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path

import pytest

import scripts.lint.py.architecture.check_forbidden_usage._main as main_module
from scripts.lint.py.architecture.check_forbidden_usage._main import (
    check_file,
    is_test_or_script_file,
    iter_python_files,
)
from scripts.lint.py.architecture.check_forbidden_usage.models import Violation


def test_iter_python_files_handles_file_and_directory(tmp_path: Path) -> None:
    """Ensure a single file and a directory are both traversed."""

    single_file = tmp_path / "single.py"
    single_file.write_text("print('noop')\n")

    assert list(iter_python_files(single_file)) == [single_file]

    package_dir = tmp_path / "pkg"
    package_dir.mkdir()
    first = package_dir / "first.py"
    first.write_text("print('first')\n")
    subdir = package_dir / "sub"
    subdir.mkdir()
    second = subdir / "second.py"
    second.write_text("print('second')\n")
    (subdir / "notes.txt").write_text("not python\n")

    collected = sorted(iter_python_files(package_dir), key=lambda path: path.name)
    assert collected == [first, second]


def test_scripts_directory_allows_print_statements(tmp_path: Path) -> None:
    """Scripts directory should allow print() without violations."""

    script_path = tmp_path / "scripts" / "helper.py"
    script_path.parent.mkdir()
    script_path.write_text("print('allowed')\n")

    assert is_test_or_script_file(script_path) is True
    assert check_file(script_path) == []


def test_check_file_reports_unicode_decode_error(tmp_path: Path) -> None:
    """Verify it reports violations when UTF-8 decoding fails."""

    bad_file = tmp_path / "bad.py"
    bad_file.write_bytes(b"\xff\xfe")

    violations = check_file(bad_file)
    assert any("unable to decode file" in violation.message for violation in violations)


def test_check_file_reports_syntax_error(tmp_path: Path) -> None:
    """Ensure SyntaxError cases produce the expected violation."""

    broken = tmp_path / "broken.py"
    broken.write_text("def broken(:\n    pass\n")

    violations = check_file(broken)
    assert any("failed to parse file" in violation.message for violation in violations)


def test_check_file_includes_inline_ignore_violations(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """check_inline_ignore_comments violations should surface via check_file."""

    target = tmp_path / "ignored.py"
    target.write_text("value = 1\n")

    def fake_checker(path: Path, content: str, tree: object) -> list[Violation]:
        return [Violation(path=path, lineno=1, col_offset=0, message="pyright suppression missing detail")]

    monkeypatch.setattr(main_module, "check_inline_ignore_comments", fake_checker)

    violations = check_file(target)
    assert any("pyright suppression missing detail" in v.message for v in violations)


def test_check_file_flags_print_usage_outside_tests_or_scripts(tmp_path: Path) -> None:
    """Regular modules must flag print() usage."""

    module = tmp_path / "module.py"
    module.write_text("print('forbidden')\n")

    violations = check_file(module)
    assert any("print() is forbidden" in violation.message for violation in violations)


def test_main_reports_violations_and_returns_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """When violations exist, main() should print them and exit with code 1."""

    bad = tmp_path / "bad.py"
    bad.write_text("print('bad')\n")

    namespace = Namespace(roots=[str(tmp_path)])
    monkeypatch.setattr(main_module, "parse_args", lambda: namespace)

    exit_code = main_module.main()
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "print() is forbidden" in captured.out
    assert "Found forbidden usage." in captured.err
