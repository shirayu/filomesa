"""Tests for scripts.check_compat_exports_python."""

from __future__ import annotations

import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

_SCRIPT_PATH = (
    Path(__file__).resolve().parents[3]
    / "scripts"
    / "lint"
    / "py"
    / "compat-exports"
    / "check_compat_exports_python.py"
)
_SPEC = spec_from_file_location("check_compat_exports_python_under_test", _SCRIPT_PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
_MODULE = module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MODULE
_SPEC.loader.exec_module(_MODULE)

Violation = _MODULE.Violation
check_file = _MODULE.check_file
main = _MODULE.main


class TestViolation:
    def test_str_format(self) -> None:
        v = Violation(path=Path("a/__init__.py"), message="bad")
        assert str(v) == "a/__init__.py: bad"


class TestCheckFile:
    def test_reports_pure_reexport_facade(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text(
            '"""Package."""\n\nfrom .settings import Settings\n\n__all__ = ["Settings"]\n',
            encoding="utf-8",
        )
        violations = check_file(path)
        assert len(violations) == 1
        assert "package facade" in violations[0].message

    def test_reports_facade_without_docstring_or_all(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text("from .services import LegacySecurityService\n", encoding="utf-8")
        violations = check_file(path)
        assert len(violations) == 1

    def test_no_violation_for_docstring_only_package_marker(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text('"""UseCase layer for application business logic."""\n', encoding="utf-8")
        assert check_file(path) == []

    def test_no_violation_for_empty_file(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text("", encoding="utf-8")
        assert check_file(path) == []

    def test_no_violation_when_module_has_other_statements(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text(
            "from .services import LegacySecurityService\n\ndef helper() -> None:\n    pass\n",
            encoding="utf-8",
        )
        assert check_file(path) == []

    def test_no_violation_with_exemption_comment_as_first_line(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text(
            "# lint: compat-export-ok - usecase package API; presentation layer imports multiple use cases at once\n"
            "\n"
            "from .create import CreateUserUseCase\n"
            "\n"
            '__all__ = ["CreateUserUseCase"]\n',
            encoding="utf-8",
        )
        assert check_file(path) == []

    def test_no_violation_with_exemption_comment_after_docstring(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text(
            '"""Forbidden usage checking modules."""\n'
            "# lint: compat-export-ok - exposes the private _main implementation as a stable public API\n"
            "\n"
            "from ._main import check_file\n"
            "\n"
            '__all__ = ["check_file"]\n',
            encoding="utf-8",
        )
        assert check_file(path) == []

    def test_no_violation_with_exemption_comment_after_multiline_docstring(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text(
            '"""Forbidden usage checking modules.\n'
            "\n"
            "Public API for the checker package.\n"
            '"""\n'
            "# lint: compat-export-ok - exposes the private _main implementation as a stable public API\n"
            "\n"
            "from ._main import check_file\n"
            "\n"
            '__all__ = ["check_file"]\n',
            encoding="utf-8",
        )
        assert check_file(path) == []

    def test_no_violation_with_exemption_comment_after_raw_docstring(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text(
            'r"""Regular expression helpers for \\w package names."""\n'
            "# lint: compat-export-ok - stable public package API\n"
            "\n"
            "from .patterns import PACKAGE_NAME_PATTERN\n"
            "\n"
            '__all__ = ["PACKAGE_NAME_PATTERN"]\n',
            encoding="utf-8",
        )
        assert check_file(path) == []

    def test_reports_violation_when_exemption_comment_has_no_reason(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text(
            '# lint: compat-export-ok -\n\nfrom .settings import Settings\n\n__all__ = ["Settings"]\n',
            encoding="utf-8",
        )
        violations = check_file(path)
        assert len(violations) == 1

    def test_reports_violation_when_exemption_comment_is_not_first_statement(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text(
            "from .settings import Settings\n"
            "\n"
            "# lint: compat-export-ok - too late to count\n"
            "\n"
            '__all__ = ["Settings"]\n',
            encoding="utf-8",
        )
        violations = check_file(path)
        assert len(violations) == 1

    def test_returns_error_violation_for_unreadable_file(self, tmp_path: Path) -> None:
        path = tmp_path / "nonexistent" / "__init__.py"
        violations = check_file(path)
        assert len(violations) == 1
        assert "failed to inspect file" in violations[0].message

    def test_returns_error_violation_for_syntax_error(self, tmp_path: Path) -> None:
        path = tmp_path / "__init__.py"
        path.write_text("def (:\n", encoding="utf-8")
        violations = check_file(path)
        assert len(violations) == 1
        assert "failed to inspect file" in violations[0].message


class TestMain:
    def test_returns_2_when_no_args(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "argv", ["check_compat_exports_python.py"])
        assert main() == 2

    def test_returns_2_when_target_dir_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "argv", ["check_compat_exports_python.py", "/nonexistent/dir"])
        assert main() == 2

    def test_returns_0_when_no_violations(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "__init__.py").write_text('"""Package."""\n', encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["check_compat_exports_python.py", str(tmp_path)])
        assert main() == 0

    def test_returns_1_when_violations_found(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "__init__.py").write_text(
            'from .settings import Settings\n\n__all__ = ["Settings"]\n', encoding="utf-8"
        )
        monkeypatch.setattr(sys, "argv", ["check_compat_exports_python.py", str(tmp_path)])
        assert main() == 1

    def test_only_checks_init_files(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "other.py").write_text(
            'from .settings import Settings\n\n__all__ = ["Settings"]\n', encoding="utf-8"
        )
        monkeypatch.setattr(sys, "argv", ["check_compat_exports_python.py", str(tmp_path)])
        assert main() == 0
