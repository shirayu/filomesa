from __future__ import annotations

from pathlib import Path
from textwrap import dedent

from scripts.lint.py.repo.check_lint_entrypoint_structure import run_check


def _write(path: Path, source: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dedent(source), encoding="utf-8")
    return path


def test_main_without_run_check_is_rejected(tmp_path: Path) -> None:
    checker = _write(
        tmp_path / "contracts" / "check_bad.py",
        """
        def main() -> int:
            return 0
        """,
    )

    assert run_check(tmp_path) == [
        f"{checker}: defines main() but no top-level run_check(); "
        "move detection logic into a top-level run_check() function that main() calls"
    ]


def test_main_with_top_level_run_check_is_accepted(tmp_path: Path) -> None:
    _write(
        tmp_path / "contracts" / "check_good.py",
        """
        def run_check() -> list[str]:
            return []


        def main() -> int:
            return int(bool(run_check()))
        """,
    )

    assert run_check(tmp_path) == []


def test_main_that_does_not_call_run_check_is_rejected(tmp_path: Path) -> None:
    checker = _write(
        tmp_path / "contracts" / "check_dead_run_check.py",
        """
        def run_check() -> list[str]:
            return []


        def main() -> int:
            return 0
        """,
    )

    assert run_check(tmp_path) == [
        f"{checker}: defines main() and run_check() but main() does not call run_check(); "
        "route detection through run_check() and keep main() focused on CLI I/O"
    ]


def test_run_check_call_inside_unused_nested_function_is_rejected(tmp_path: Path) -> None:
    checker = _write(
        tmp_path / "contracts" / "check_nested_dead_call.py",
        """
        def run_check() -> list[str]:
            return []


        def main() -> int:
            def unused() -> list[str]:
                return run_check()

            return 0
        """,
    )

    assert run_check(tmp_path) == [
        f"{checker}: defines main() and run_check() but main() does not call run_check(); "
        "route detection through run_check() and keep main() focused on CLI I/O"
    ]


def test_run_check_raising_system_exit_is_rejected(tmp_path: Path) -> None:
    checker = _write(
        tmp_path / "contracts" / "check_raise_system_exit.py",
        """
        def run_check() -> list[str]:
            raise SystemExit
        """,
    )

    assert run_check(tmp_path) == [
        f"{checker}:3: run_check() terminates the process directly; "
        "return issues instead and let main() decide the exit code"
    ]


def test_run_check_raising_system_exit_call_is_rejected(tmp_path: Path) -> None:
    checker = _write(
        tmp_path / "contracts" / "check_raise_system_exit_call.py",
        """
        def run_check() -> list[str]:
            raise SystemExit(1)
        """,
    )

    assert run_check(tmp_path) == [
        f"{checker}:3: run_check() terminates the process directly; "
        "return issues instead and let main() decide the exit code"
    ]


def test_run_check_calling_sys_exit_is_rejected(tmp_path: Path) -> None:
    checker = _write(
        tmp_path / "contracts" / "check_sys_exit.py",
        """
        import sys


        def run_check() -> list[str]:
            sys.exit(1)
            return []
        """,
    )

    assert run_check(tmp_path) == [
        f"{checker}:6: run_check() terminates the process directly; "
        "return issues instead and let main() decide the exit code"
    ]


def test_run_check_calling_bare_exit_is_rejected(tmp_path: Path) -> None:
    checker = _write(
        tmp_path / "contracts" / "check_bare_exit.py",
        """
        def run_check() -> list[str]:
            exit(1)
            return []
        """,
    )

    assert run_check(tmp_path) == [
        f"{checker}:3: run_check() terminates the process directly; "
        "return issues instead and let main() decide the exit code"
    ]


def test_run_check_calling_bare_quit_is_rejected(tmp_path: Path) -> None:
    checker = _write(
        tmp_path / "contracts" / "check_bare_quit.py",
        """
        def run_check() -> list[str]:
            quit(1)
            return []
        """,
    )

    assert run_check(tmp_path) == [
        f"{checker}:3: run_check() terminates the process directly; "
        "return issues instead and let main() decide the exit code"
    ]


def test_run_check_termination_inside_nested_function_is_not_flagged(tmp_path: Path) -> None:
    _write(
        tmp_path / "contracts" / "check_nested_termination.py",
        """
        def run_check() -> list[str]:
            def _unreachable_helper() -> None:
                raise SystemExit(1)

            return []
        """,
    )

    assert run_check(tmp_path) == []


def test_run_check_raising_ordinary_exception_is_not_flagged(tmp_path: Path) -> None:
    _write(
        tmp_path / "contracts" / "check_ordinary_exception.py",
        """
        def run_check() -> list[str]:
            raise ValueError("not a process termination")
        """,
    )

    assert run_check(tmp_path) == []
