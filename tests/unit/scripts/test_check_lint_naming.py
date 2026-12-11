from __future__ import annotations

from pathlib import Path

from scripts.lint.py.repo.check_lint_naming import run_check


def _touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    return path


def test_checker_directory_directly_under_py_group_is_rejected(tmp_path: Path) -> None:
    py_root = tmp_path / "py"
    ts_root = tmp_path / "ts"
    checker_dir = py_root / "architecture" / "architecture_checker"
    _touch(checker_dir / "main.py")

    assert run_check(py_root, ts_root) == [
        f"{checker_dir}: a checker implementation package does not belong directly under "
        f"{py_root}/<group>/; move the implementation to scripts/packages/ and keep a thin "
        "check-/check_ entrypoint here"
    ]


def test_checker_directory_directly_under_ts_group_is_rejected(tmp_path: Path) -> None:
    py_root = tmp_path / "py"
    ts_root = tmp_path / "ts"
    checker_dir = ts_root / "architecture" / "some_checker"
    _touch(checker_dir / "index.ts")

    assert run_check(py_root, ts_root) == [
        f"{checker_dir}: a checker implementation package does not belong directly under "
        f"{ts_root}/<group>/; move the implementation to scripts/packages/ and keep a thin "
        "check-/check_ entrypoint here"
    ]


def test_non_checker_subdirectory_is_accepted(tmp_path: Path) -> None:
    py_root = tmp_path / "py"
    ts_root = tmp_path / "ts"
    _touch(ts_root / "contracts" / "semantic-types-frontend" / "candidates.ts")
    _touch(py_root / "architecture" / "check_forbidden_usage" / "_main.py")

    assert run_check(py_root, ts_root) == []


def test_linter_in_file_name_is_rejected(tmp_path: Path) -> None:
    py_root = tmp_path / "py"
    ts_root = tmp_path / "ts"
    bad_file = ts_root / "repo" / "check-run-linter.ts"
    _touch(bad_file)

    assert run_check(py_root, ts_root) == [
        f"{bad_file}: name must not contain 'linter'; use 'lint' (mechanism) or 'check'/'checker'"
    ]


def test_linter_in_directory_name_is_rejected(tmp_path: Path) -> None:
    py_root = tmp_path / "py"
    ts_root = tmp_path / "ts"
    bad_dir = py_root / "repo" / "custom_linter"
    _touch(bad_dir / "check_thing.py")

    assert run_check(py_root, ts_root) == [
        f"{bad_dir}: name must not contain 'linter'; use 'lint' (mechanism) or 'check'/'checker'"
    ]


def test_clean_tree_has_no_issues(tmp_path: Path) -> None:
    py_root = tmp_path / "py"
    ts_root = tmp_path / "ts"
    _touch(py_root / "contracts" / "check_error_codes.py")
    _touch(ts_root / "contracts" / "check-contract-literals.ts")

    assert run_check(py_root, ts_root) == []
