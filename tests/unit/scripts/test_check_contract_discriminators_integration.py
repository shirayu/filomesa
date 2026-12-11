"""Integration tests for check_contract_discriminators (run_check + main)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lint.py.contracts.check_contract_discriminators import (
    _FRONTEND_WORKFLOW_TYPES,
    Violation,
    check_backend,
    check_ts_types,
    main,
    run_check,
)

_BACKEND_REL = Path("filomesa/domain/value_objects/content_part.py")
_API_TYPES_REL = Path("frontend/src/types/api/types.gen.ts")
_ZOD_REL = Path("frontend/src/types/api/zod.gen.ts")


def _write(tmp_path: Path, rel: Path, body: str) -> None:
    p = tmp_path / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")


def _make_empty_files(tmp_path: Path) -> None:
    for rel in (_API_TYPES_REL, _ZOD_REL, _FRONTEND_WORKFLOW_TYPES):
        _write(tmp_path, rel, "")


class TestRunCheck:
    def test_passes_on_actual_repo(self) -> None:
        root = Path(__file__).resolve().parents[3]
        violations = run_check(root)
        assert violations == [], [str(v) for v in violations]

    def test_returns_violations_when_backend_broken(self, tmp_path: Path) -> None:
        body = "class TextPart:\n    type: ContentPartType = ContentPartType.TEXT\n    text: str\n"
        _write(tmp_path, _BACKEND_REL, body)
        _make_empty_files(tmp_path)
        assert len(run_check(tmp_path)) > 0

    def test_violation_str_format(self) -> None:
        v = Violation(path=Path("some/file.py"), line=42, message="bad field")
        s = str(v)
        assert "some/file.py" in s
        assert "42" in s
        assert "bad field" in s


class TestMain:
    def test_exits_zero_on_real_repo(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(Path(__file__).resolve().parents[3])
        assert main() == 0

    def test_exits_nonzero_when_violations(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        _write(tmp_path, _BACKEND_REL, "class TextPart:\n    text: str\n")
        _make_empty_files(tmp_path)
        monkeypatch.setattr(
            "scripts.lint.py.contracts.check_contract_discriminators.run_check",
            lambda: check_backend(tmp_path),
        )
        assert main() != 0

    def test_exits_zero_uses_check_ts_types(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "scripts.lint.py.contracts.check_contract_discriminators.run_check",
            lambda: check_ts_types(tmp_path, _API_TYPES_REL),
        )
        assert main() != 0
