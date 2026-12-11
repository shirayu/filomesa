"""Independent fixtures for the assertion-quality inventory closure checker.

The fixture trees and fixture inventories below are hand-written; they do not
share derivation logic with the production inventory artifact, which is the
independently reviewed expectation the checker compares findings against.
"""

from __future__ import annotations

import json
from pathlib import Path

from scripts.packages.test_quality.assertion_inventory import (
    INVENTORY_ID,
    MODULE_LEVEL_IDENTITY,
    PYTHON_RULES,
    TYPESCRIPT_RULES,
    Disposition,
    Inventory,
    Rule,
    Violation,
    run_check,
)

PRODUCTION_INVENTORY = Path("config/lint/assertion-quality-inventory.json")


def _row(
    rule: str,
    path: str,
    identity: str,
    disposition: str,
    *,
    owner: str = "owner-task",
    proof: str = "reviewed proof",
    promotion_eligible: bool | None = None,
) -> dict[str, object]:
    eligible = disposition != "source_assignment" if promotion_eligible is None else promotion_eligible
    return {
        "row_id": f"{rule}|{path}|{identity}",
        "rule": rule,
        "path": path,
        "test_identity": identity,
        "disposition": disposition,
        "disposition_owner": owner,
        "proof": proof,
        "promotion_eligible": eligible,
    }


def _write_repo(tmp_path: Path, test_source: str, rows: list[dict[str, object]]) -> None:
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_sample.py").write_text(test_source, encoding="utf-8")
    _write_inventory(tmp_path, rows)


def _write_inventory(tmp_path: Path, rows: list[dict[str, object]]) -> None:
    config_dir = tmp_path / "config" / "lint"
    config_dir.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "inventory_id": INVENTORY_ID, "rows": rows}
    (config_dir / "assertion-quality-inventory.json").write_text(json.dumps(payload), encoding="utf-8")


def _messages(violations: list[Violation]) -> list[str]:
    return [str(violation) for violation in violations]


def test_green_when_open_rows_match_and_closed_rows_stay_absent(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
def test_assigned():
    value = 1

def test_exempt():  # lint: allow-no-assert - fixture contract
    value = 2
""",
        [
            _row("assertion-present", "tests/test_sample.py", "test_assigned", "source_assignment", owner="other-task"),
            _row("assertion-present", "tests/test_sample.py", "test_exempt", "reasoned_exemption"),
        ],
    )

    assert run_check(tmp_path) == []


def test_untriaged_finding_fails(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
def test_assigned():
    value = 1

def test_new():
    value = 2
""",
        [_row("assertion-present", "tests/test_sample.py", "test_assigned", "source_assignment")],
    )

    messages = _messages(run_check(tmp_path))

    assert len(messages) == 1
    assert "untriaged assertion-quality finding" in messages[0]
    assert "assertion-present|tests/test_sample.py|test_new" in messages[0]


def test_stale_source_assignment_fails(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
def test_healthy():
    assert value == 1
""",
        [_row("assertion-present", "tests/test_sample.py", "test_gone", "source_assignment")],
    )

    messages = _messages(run_check(tmp_path))

    assert len(messages) == 1
    assert "stale source assignment" in messages[0]
    assert "test_gone" in messages[0]


def test_reopened_closed_row_fails(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
def test_reopened():
    value = 1
""",
        [_row("assertion-present", "tests/test_sample.py", "test_reopened", "observable_contract_test")],
    )

    messages = _messages(run_check(tmp_path))

    assert len(messages) == 1
    assert "closed inventory row is reported again" in messages[0]
    assert "test_reopened" in messages[0]


def test_trivial_assert_rule_is_covered(tmp_path: Path) -> None:
    source = """
def test_true():
    assert True
"""
    _write_repo(
        tmp_path,
        source,
        [
            _row("assertion-present", "tests/test_sample.py", "test_true", "source_assignment"),
            _row("trivial-assert", "tests/test_sample.py", "test_true", "source_assignment"),
        ],
    )
    assert run_check(tmp_path) == []

    _write_inventory(
        tmp_path,
        [_row("assertion-present", "tests/test_sample.py", "test_true", "source_assignment")],
    )
    messages = _messages(run_check(tmp_path))
    assert len(messages) == 1
    assert "untriaged assertion-quality finding trivial-assert|tests/test_sample.py|test_true" in messages[0]


def test_class_nested_identity_is_class_qualified(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
class TestGroup:
    def test_method(self):
        value = 1
""",
        [_row("assertion-present", "tests/test_sample.py", "TestGroup.test_method", "source_assignment")],
    )

    assert run_check(tmp_path) == []


def test_module_level_finding_identity(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
assert True
""",
        [_row("trivial-assert", "tests/test_sample.py", MODULE_LEVEL_IDENTITY, "source_assignment")],
    )

    assert run_check(tmp_path) == []


def test_promotion_eligibility_must_match_disposition(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
def test_assigned():
    value = 1
""",
        [
            _row(
                "assertion-present",
                "tests/test_sample.py",
                "test_assigned",
                "source_assignment",
                promotion_eligible=True,
            )
        ],
    )

    messages = _messages(run_check(tmp_path))

    assert any("promotion_eligible must be False" in message for message in messages)


def test_row_id_must_match_finding_coordinates(tmp_path: Path) -> None:
    row = _row("assertion-present", "tests/test_sample.py", "test_assigned", "source_assignment")
    row["row_id"] = "assertion-present|tests/other.py|test_assigned"
    _write_repo(tmp_path, "def test_assigned():\n    value = 1\n", [row])

    messages = _messages(run_check(tmp_path))

    assert any("does not match finding identity" in message for message in messages)


def test_duplicate_row_ids_fail(tmp_path: Path) -> None:
    row = _row("assertion-present", "tests/test_sample.py", "test_assigned", "source_assignment")
    _write_repo(tmp_path, "def test_assigned():\n    value = 1\n", [row, dict(row)])

    messages = _messages(run_check(tmp_path))

    assert any("duplicate inventory row id" in message for message in messages)


def test_absolute_path_row_fails(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        "def test_assigned():\n    value = 1\n",
        [_row("assertion-present", "/etc/passwd", "test_assigned", "source_assignment")],
    )

    messages = _messages(run_check(tmp_path))

    assert any("path must be repository-relative" in message for message in messages)


def test_unknown_inventory_id_fails(tmp_path: Path) -> None:
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_sample.py").write_text("def test_ok():\n    assert True is True or False\n", encoding="utf-8")
    config_dir = tmp_path / "config" / "lint"
    config_dir.mkdir(parents=True)
    rows = [_row("assertion-present", "tests/test_sample.py", "test_ok", "observable_contract_test")]
    (config_dir / "assertion-quality-inventory.json").write_text(
        json.dumps({"version": 1, "inventory_id": "wrong-id", "rows": rows}), encoding="utf-8"
    )

    messages = _messages(run_check(tmp_path))

    assert any("inventory_id must be" in message for message in messages)


def test_missing_inventory_fails(tmp_path: Path) -> None:
    messages = _messages(run_check(tmp_path))

    assert messages == ["config/lint/assertion-quality-inventory.json:1:1 assertion quality inventory is missing"]


def test_invalid_json_fails(tmp_path: Path) -> None:
    config_dir = tmp_path / "config" / "lint"
    config_dir.mkdir(parents=True)
    (config_dir / "assertion-quality-inventory.json").write_text("{not json", encoding="utf-8")

    messages = _messages(run_check(tmp_path))

    assert any("invalid JSON" in message for message in messages)


def test_schema_violation_fails(tmp_path: Path) -> None:
    row = _row("assertion-present", "tests/test_sample.py", "test_assigned", "source_assignment")
    row["unexpected_field"] = True
    _write_repo(tmp_path, "def test_assigned():\n    value = 1\n", [row])

    messages = _messages(run_check(tmp_path))

    assert any("inventory schema violation" in message for message in messages)


def test_production_inventory_parses_and_is_internally_consistent() -> None:
    payload = json.loads(PRODUCTION_INVENTORY.read_text(encoding="utf-8"))
    inventory = Inventory.model_validate(payload)

    assert inventory.inventory_id == INVENTORY_ID
    row_ids = [row.row_id for row in inventory.rows]
    assert len(row_ids) == len(set(row_ids))
    for row in inventory.rows:
        assert row.rule in PYTHON_RULES | TYPESCRIPT_RULES
        assert row.row_id == f"{row.rule.value}|{row.path}|{row.test_identity}"
        assert row.promotion_eligible is (row.disposition is not Disposition.SOURCE_ASSIGNMENT)


def test_rule_slices_cover_every_rule_without_overlap() -> None:
    assert PYTHON_RULES | TYPESCRIPT_RULES == frozenset(Rule)
    assert not (PYTHON_RULES & TYPESCRIPT_RULES)
