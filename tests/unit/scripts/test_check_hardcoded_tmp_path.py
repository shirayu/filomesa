"""Tests for scripts.check_hardcoded_tmp_path."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from scripts.lint.py.tests.check_hardcoded_tmp_path import check_file, main


class TestCheckFile:
    def test_reports_violation_for_bare_tmp(self, tmp_path: Path) -> None:
        path = tmp_path / "test_mod.py"
        path.write_text('value = "/tmp"\n', encoding="utf-8")  # lint: tmp-path-exempt - fixture source text
        violations = check_file(path)
        assert len(violations) == 1

    def test_reports_violation_for_tmp_subpath(self, tmp_path: Path) -> None:
        path = tmp_path / "test_mod.py"
        path.write_text(
            'from pathlib import Path\np = Path("/tmp/foo.json")\n',  # lint: tmp-path-exempt - fixture source text
            encoding="utf-8",
        )
        violations = check_file(path)
        assert len(violations) == 1

    def test_no_violation_for_unrelated_path(self, tmp_path: Path) -> None:
        path = tmp_path / "test_mod.py"
        path.write_text('from pathlib import Path\np = Path("/nonexistent/foo.json")\n', encoding="utf-8")
        violations = check_file(path)
        assert violations == []

    def test_no_violation_for_tmp_prefixed_but_different_dir(self, tmp_path: Path) -> None:
        path = tmp_path / "test_mod.py"
        path.write_text('value = "/tmpfoo"\n', encoding="utf-8")
        violations = check_file(path)
        assert violations == []

    def test_no_violation_with_inline_exemption(self, tmp_path: Path) -> None:
        path = tmp_path / "test_mod.py"
        exempt_marker = "# lint: tmp-path-exempt - documented example"
        source = f'value = "/tmp"  {exempt_marker}\n'  # lint: tmp-path-exempt - fixture source text
        path.write_text(source, encoding="utf-8")
        violations = check_file(path)
        assert violations == []


class TestMain:
    def test_returns_2_when_no_args(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "argv", ["check_hardcoded_tmp_path.py"])
        assert main() == 2

    def test_returns_2_when_target_dir_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "argv", ["check_hardcoded_tmp_path.py", "/nonexistent/dir"])
        assert main() == 2

    def test_returns_0_when_no_violations(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "test_clean.py").write_text('value = "/nonexistent/foo"\n', encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["check_hardcoded_tmp_path.py", str(tmp_path)])
        assert main() == 0

    def test_returns_1_when_violations_found(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        (tmp_path / "test_bad.py").write_text(
            'value = "/tmp/foo"\n',  # lint: tmp-path-exempt - fixture source text
            encoding="utf-8",
        )
        monkeypatch.setattr(sys, "argv", ["check_hardcoded_tmp_path.py", str(tmp_path)])
        assert main() == 1
