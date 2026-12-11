"""Tests for scripts.check_forbidden_delete_false_tempfile."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from scripts.lint.py.repo.check_forbidden_delete_false_tempfile import check_file, main


class TestCheckFile:
    def test_reports_violation_for_named_temporary_file_delete_false(self, tmp_path: Path) -> None:
        path = tmp_path / "mod.py"
        path.write_text(
            "from tempfile import NamedTemporaryFile\nwith NamedTemporaryFile(delete=False) as f:\n    f.write(b'x')\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert len(violations) == 1
        assert "NamedTemporaryFile" in violations[0].message

    def test_reports_violation_for_module_qualified_call(self, tmp_path: Path) -> None:
        path = tmp_path / "mod.py"
        path.write_text(
            "import tempfile\nwith tempfile.NamedTemporaryFile(delete=False) as f:\n    pass\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert len(violations) == 1

    def test_reports_violation_for_mkstemp(self, tmp_path: Path) -> None:
        path = tmp_path / "mod.py"
        path.write_text("import tempfile\npath = tempfile.mkstemp()\n", encoding="utf-8")
        violations = check_file(path)
        assert len(violations) == 1
        assert "mkstemp" in violations[0].message

    def test_no_violation_for_default_named_temporary_file(self, tmp_path: Path) -> None:
        path = tmp_path / "mod.py"
        path.write_text(
            "from tempfile import NamedTemporaryFile\nwith NamedTemporaryFile() as f:\n    pass\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert violations == []

    def test_no_violation_for_delete_true(self, tmp_path: Path) -> None:
        path = tmp_path / "mod.py"
        path.write_text(
            "from tempfile import NamedTemporaryFile\nwith NamedTemporaryFile(delete=True) as f:\n    pass\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert violations == []

    def test_no_violation_with_inline_exemption(self, tmp_path: Path) -> None:
        path = tmp_path / "mod.py"
        path.write_text(
            "from tempfile import NamedTemporaryFile\n"
            "with NamedTemporaryFile(delete=False) as f:  # lint: tempfile-exempt - cleaned up in finally\n"
            "    pass\n",
            encoding="utf-8",
        )
        violations = check_file(path)
        assert violations == []


class TestMain:
    def test_returns_2_when_no_args(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "argv", ["check_forbidden_delete_false_tempfile.py"])
        assert main() == 2

    def test_returns_2_when_target_dir_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "argv", ["check_forbidden_delete_false_tempfile.py", "/nonexistent/dir"])
        assert main() == 2

    def test_returns_0_when_no_violations(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "clean.py").write_text(
            "from tempfile import NamedTemporaryFile\nwith NamedTemporaryFile() as f:\n    pass\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(sys, "argv", ["check_forbidden_delete_false_tempfile.py", str(tmp_path)])
        assert main() == 0

    def test_returns_1_when_violations_found(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "bad.py").write_text(
            "from tempfile import NamedTemporaryFile\nwith NamedTemporaryFile(delete=False) as f:\n    pass\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(sys, "argv", ["check_forbidden_delete_false_tempfile.py", str(tmp_path)])
        assert main() == 1
