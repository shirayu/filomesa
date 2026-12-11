"""Tests for SQLModel FK delete rule lint."""

from pathlib import Path
from textwrap import dedent

import pytest

from scripts.lint.py.architecture import check_fk_delete_rules
from scripts.lint.py.architecture.check_fk_delete_rules import check_file


def _write_model(root: Path, source: str, name: str = "sample_models.py") -> Path:
    path = root / name
    path.write_text(dedent(source), encoding="utf-8")
    return Path(name)


def _messages(root: Path, source: str, name: str = "sample_models.py") -> list[str]:
    return [violation.message for violation in check_file(_write_model(root, source, name), root)]


def test_field_foreign_key_shorthand_is_a_violation(tmp_path: Path) -> None:
    assert _messages(
        tmp_path,
        """
        class Child:
            parent_id: int = Field(foreign_key="parent.id")
        """,
    ) == [
        "uses Field(foreign_key=...) shorthand which cannot specify ondelete. "
        "Use sa_column=Column(ForeignKey(..., ondelete=...)) instead."
    ]


def test_cascade_and_set_null_must_be_in_matching_allowlists(tmp_path: Path) -> None:
    assert _messages(
        tmp_path,
        """
        class Child:
            parent_id: int = Field(sa_column=Column(ForeignKey("parent.id", ondelete="CASCADE")))
            optional_parent_id: int | None = Field(sa_column=Column(ForeignKey("parent.id", ondelete="SET NULL")))
        """,
    ) == [
        "has ondelete='CASCADE' but is not in REQUIRED_CASCADE allowlist.",
        "has ondelete='SET NULL' but is not in REQUIRED_SET_NULL allowlist.",
    ]


def test_foreign_key_without_ondelete_must_be_allowlisted(tmp_path: Path) -> None:
    assert _messages(
        tmp_path,
        """
        class Child:
            parent_id: int = Field(sa_column=Column(ForeignKey("parent.id")))
        """,
    ) == [
        "ForeignKey has no ondelete rule and is not in any allowlist. "
        "Add to REQUIRED_CASCADE, REQUIRED_SET_NULL, or ALLOWED_NO_ACTION with a comment explaining why."
    ]


def test_allowlisted_cascade_set_null_and_no_action_pass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check_fk_delete_rules, "REQUIRED_CASCADE", frozenset({("sample_models", "Child", "parent_id")}))
    monkeypatch.setattr(
        check_fk_delete_rules,
        "REQUIRED_SET_NULL",
        frozenset({("sample_models", "Child", "optional_parent_id")}),
    )
    monkeypatch.setattr(check_fk_delete_rules, "ALLOWED_NO_ACTION", frozenset({("sample_models", "Child", "audit_id")}))

    assert (
        _messages(
            tmp_path,
            """
        class Child:
            parent_id: int = Field(sa_column=Column(ForeignKey("parent.id", ondelete="CASCADE")))
            optional_parent_id: int | None = Field(sa_column=Column(ForeignKey("parent.id", ondelete="SET NULL")))
            audit_id: int = Field(sa_column=Column(ForeignKey("audit.id")))
        """,
        )
        == []
    )


def test_attribute_foreign_key_call_is_detected(tmp_path: Path) -> None:
    assert _messages(
        tmp_path,
        """
        class Child:
            parent_id: int = Field(sa_column=Column(sa.ForeignKey("parent.id", ondelete="CASCADE")))
        """,
    ) == ["has ondelete='CASCADE' but is not in REQUIRED_CASCADE allowlist."]


def test_non_foreign_key_fields_are_ignored(tmp_path: Path) -> None:
    assert (
        _messages(
            tmp_path,
            """
        class Child:
            name: str = Field(default="")
        """,
        )
        == []
    )


def test_run_check_uses_configured_model_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _write_model(
        tmp_path,
        """
        class Child:
            parent_id: int = Field(foreign_key="parent.id")
        """,
    )
    monkeypatch.setattr(check_fk_delete_rules, "_MODEL_FILES", (path,))

    violations = check_fk_delete_rules.run_check(tmp_path)

    assert len(violations) == 1
    assert str(violations[0]).startswith("sample_models.py  [Child.parent_id]")
