"""Independent fixtures for the time-dependence inventory closure checker.

The fixture trees and fixture inventories below are hand-written; they do not
share derivation logic with the production inventory artifact, which is the
independently reviewed expectation the checker compares findings against.
"""

from __future__ import annotations

import json
from pathlib import Path

from scripts.packages.test_quality.time_inventory import (
    INVENTORY_ID,
    MODULE_LEVEL_IDENTITY,
    Category,
    Disposition,
    Inventory,
    Rule,
    Violation,
    run_check,
)

PRODUCTION_INVENTORY = Path("config/lint/time-dependence-inventory.json")

SCHEDULER_OWNER = "scheduler-supervisor-controlled-time-tests"
PERFORMANCE_OWNER = "performance-test-runner-isolation-contract-revision"
CLOSURE_OWNER = "time-dependence-production-inventory-closure"


def _row(
    rule: str,
    path: str,
    identity: str,
    disposition: str,
    *,
    category: str | None = None,
    owner: str | None = None,
    proof: str = "reviewed proof",
    promotion_eligible: bool | None = None,
) -> dict[str, object]:
    closed = disposition != "source_assignment"
    if category is None:
        category = "scheduler_supervisor_state_wait" if not closed else "provider_lifecycle_cleanup"
    if owner is None:
        owner = SCHEDULER_OWNER if not closed else CLOSURE_OWNER
    eligible = closed if promotion_eligible is None else promotion_eligible
    return {
        "row_id": f"{rule}|{path}|{identity}",
        "rule": rule,
        "category": category,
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
    (config_dir / "time-dependence-inventory.json").write_text(json.dumps(payload), encoding="utf-8")


def _messages(violations: list[Violation]) -> list[str]:
    return [str(violation) for violation in violations]


def test_green_when_open_rows_match_and_closed_rows_stay_absent(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
import time

def test_assigned():
    time.sleep(0.1)

def test_exempt():
    time.sleep(0.1)  # lint: allow-real-sleep - fixture contract
""",
        [
            _row("real-sleep", "tests/test_sample.py", "test_assigned", "source_assignment"),
            _row("real-sleep", "tests/test_sample.py", "test_exempt", "reasoned_exemption"),
        ],
    )

    assert run_check(tmp_path) == []


def test_untriaged_sleep_fails(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
import time

def test_assigned():
    time.sleep(0.1)

def test_new():
    time.sleep(0.2)
""",
        [_row("real-sleep", "tests/test_sample.py", "test_assigned", "source_assignment")],
    )

    messages = _messages(run_check(tmp_path))

    assert len(messages) == 1
    assert "untriaged time-dependence finding" in messages[0]
    assert "real-sleep|tests/test_sample.py|test_new" in messages[0]


def test_wall_clock_finding_maps_to_its_rule(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
def test_wall_clock():
    assert elapsed < 1
""",
        [_row("real-sleep", "tests/test_sample.py", "test_wall_clock", "source_assignment")],
    )

    messages = _messages(run_check(tmp_path))

    assert any(
        "untriaged time-dependence finding wall-clock|tests/test_sample.py|test_wall_clock" in m for m in messages
    )
    assert any("stale source assignment real-sleep|tests/test_sample.py|test_wall_clock" in m for m in messages)


def test_stale_source_assignment_fails(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
def test_healthy():
    assert value == 1
""",
        [_row("real-sleep", "tests/test_sample.py", "test_gone", "source_assignment")],
    )

    messages = _messages(run_check(tmp_path))

    assert len(messages) == 1
    assert "stale source assignment" in messages[0]
    assert "test_gone" in messages[0]


def test_reopened_closed_row_fails(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
import time

def test_reopened():
    time.sleep(0.1)
""",
        [_row("real-sleep", "tests/test_sample.py", "test_reopened", "observable_contract_test")],
    )

    messages = _messages(run_check(tmp_path))

    assert len(messages) == 1
    assert "closed inventory row is reported again" in messages[0]
    assert "test_reopened" in messages[0]


def test_partially_closed_test_is_not_masked(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
import time

def test_two_sleeps():
    time.sleep(0.1)  # lint: allow-real-sleep - fixture contract
    time.sleep(0.2)
""",
        [_row("real-sleep", "tests/test_sample.py", "test_two_sleeps", "observable_contract_test")],
    )

    messages = _messages(run_check(tmp_path))

    assert len(messages) == 1
    assert "closed inventory row is reported again" in messages[0]


def test_multiple_findings_share_one_row(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
import time

def test_two_sleeps():
    time.sleep(0.1)
    time.sleep(0.2)
""",
        [_row("real-sleep", "tests/test_sample.py", "test_two_sleeps", "source_assignment")],
    )

    assert run_check(tmp_path) == []


def test_nested_helper_identity_is_scope_qualified(tmp_path: Path) -> None:
    source = """
import time

def test_race():
    async def expire():
        time.sleep(0.1)
"""
    _write_repo(
        tmp_path,
        source,
        [_row("real-sleep", "tests/test_sample.py", "test_race.expire", "source_assignment")],
    )
    assert run_check(tmp_path) == []

    _write_inventory(
        tmp_path,
        [_row("real-sleep", "tests/test_sample.py", "expire", "source_assignment")],
    )
    messages = _messages(run_check(tmp_path))
    assert any(
        "untriaged time-dependence finding real-sleep|tests/test_sample.py|test_race.expire" in m for m in messages
    )


def test_class_nested_identity_is_class_qualified(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
class TestGroup:
    def test_method(self):
        assert elapsed < 1
""",
        [
            _row(
                "wall-clock",
                "tests/test_sample.py",
                "TestGroup.test_method",
                "source_assignment",
                category="performance_wall_clock",
                owner=PERFORMANCE_OWNER,
            )
        ],
    )

    assert run_check(tmp_path) == []


def test_module_level_finding_identity(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
import time

time.sleep(0.1)
""",
        [_row("real-sleep", "tests/test_sample.py", MODULE_LEVEL_IDENTITY, "source_assignment")],
    )

    assert run_check(tmp_path) == []


def test_source_assignment_owner_must_be_an_active_task(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
import time

def test_assigned():
    time.sleep(0.1)
""",
        [
            _row(
                "real-sleep",
                "tests/test_sample.py",
                "test_assigned",
                "source_assignment",
                owner="time-dependence-error-promotion",
            )
        ],
    )

    messages = _messages(run_check(tmp_path))

    assert any("source assignment owner must be one of" in message for message in messages)


def test_category_must_match_source_assignment_owner(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
import time

def test_assigned():
    time.sleep(0.1)
""",
        [
            _row(
                "real-sleep",
                "tests/test_sample.py",
                "test_assigned",
                "source_assignment",
                category="performance_wall_clock",
                owner=SCHEDULER_OWNER,
            )
        ],
    )

    messages = _messages(run_check(tmp_path))

    assert any("does not match owner" in message for message in messages)


def test_closed_rows_must_be_owned_by_the_closure_task(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
def test_healthy():
    assert value == 1
""",
        [
            _row(
                "real-sleep",
                "tests/test_sample.py",
                "test_exempt",
                "reasoned_exemption",
                category="scheduler_supervisor_state_wait",
                owner=SCHEDULER_OWNER,
            )
        ],
    )

    messages = _messages(run_check(tmp_path))

    assert any(f"closed disposition owner must be {CLOSURE_OWNER}" in message for message in messages)


def test_promotion_eligibility_must_match_disposition(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        """
import time

def test_assigned():
    time.sleep(0.1)
""",
        [_row("real-sleep", "tests/test_sample.py", "test_assigned", "source_assignment", promotion_eligible=True)],
    )

    messages = _messages(run_check(tmp_path))

    assert any("promotion_eligible must be False" in message for message in messages)


def test_row_id_must_match_finding_coordinates(tmp_path: Path) -> None:
    row = _row("real-sleep", "tests/test_sample.py", "test_assigned", "source_assignment")
    row["row_id"] = "real-sleep|tests/other.py|test_assigned"
    _write_repo(tmp_path, "import time\n\ndef test_assigned():\n    time.sleep(0.1)\n", [row])

    messages = _messages(run_check(tmp_path))

    assert any("does not match finding identity" in message for message in messages)


def test_duplicate_row_ids_fail(tmp_path: Path) -> None:
    row = _row("real-sleep", "tests/test_sample.py", "test_assigned", "source_assignment")
    _write_repo(tmp_path, "import time\n\ndef test_assigned():\n    time.sleep(0.1)\n", [row, dict(row)])

    messages = _messages(run_check(tmp_path))

    assert any("duplicate inventory row id" in message for message in messages)


def test_absolute_path_row_fails(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        "import time\n\ndef test_assigned():\n    time.sleep(0.1)\n",
        [_row("real-sleep", "/etc/passwd", "test_assigned", "source_assignment")],
    )

    messages = _messages(run_check(tmp_path))

    assert any("path must be repository-relative" in message for message in messages)


def test_unknown_inventory_id_fails(tmp_path: Path) -> None:
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_sample.py").write_text("def test_ok():\n    assert 1 == 1\n", encoding="utf-8")
    config_dir = tmp_path / "config" / "lint"
    config_dir.mkdir(parents=True)
    rows = [_row("real-sleep", "tests/test_sample.py", "test_ok", "observable_contract_test")]
    (config_dir / "time-dependence-inventory.json").write_text(
        json.dumps({"version": 1, "inventory_id": "wrong-id", "rows": rows}), encoding="utf-8"
    )

    messages = _messages(run_check(tmp_path))

    assert any("inventory_id must be" in message for message in messages)


def test_missing_inventory_fails(tmp_path: Path) -> None:
    messages = _messages(run_check(tmp_path))

    assert messages == ["config/lint/time-dependence-inventory.json:1:1 time-dependence inventory is missing"]


def test_invalid_json_fails(tmp_path: Path) -> None:
    config_dir = tmp_path / "config" / "lint"
    config_dir.mkdir(parents=True)
    (config_dir / "time-dependence-inventory.json").write_text("{not json", encoding="utf-8")

    messages = _messages(run_check(tmp_path))

    assert any("invalid JSON" in message for message in messages)


def test_schema_violation_fails(tmp_path: Path) -> None:
    row = _row("real-sleep", "tests/test_sample.py", "test_assigned", "source_assignment")
    row["unexpected_field"] = True
    _write_repo(tmp_path, "import time\n\ndef test_assigned():\n    time.sleep(0.1)\n", [row])

    messages = _messages(run_check(tmp_path))

    assert any("inventory schema violation" in message for message in messages)


def test_unclassifiable_finding_fails_closed(tmp_path: Path) -> None:
    _write_repo(
        tmp_path,
        "def test_broken(:\n",
        [_row("real-sleep", "tests/test_sample.py", "test_assigned", "source_assignment")],
    )

    messages = _messages(run_check(tmp_path))

    assert any("unclassifiable time-dependence finding" in message for message in messages)


def test_production_inventory_parses_and_is_internally_consistent() -> None:
    payload = json.loads(PRODUCTION_INVENTORY.read_text(encoding="utf-8"))
    inventory = Inventory.model_validate(payload)

    assert inventory.inventory_id == INVENTORY_ID
    row_ids = [row.row_id for row in inventory.rows]
    assert len(row_ids) == len(set(row_ids))
    for row in inventory.rows:
        assert row.row_id == f"{row.rule.value}|{row.path}|{row.test_identity}"
        assert row.promotion_eligible is (
            row.disposition
            in {
                Disposition.REASONED_EXEMPTION,
                Disposition.OBSERVABLE_CONTRACT_TEST,
                Disposition.DELETION_WITH_INDEPENDENT_EVIDENCE,
            }
        )
        if row.disposition is Disposition.SOURCE_ASSIGNMENT:
            expected_category = {
                SCHEDULER_OWNER: Category.SCHEDULER_SUPERVISOR_STATE_WAIT,
                PERFORMANCE_OWNER: Category.PERFORMANCE_WALL_CLOCK,
            }[row.disposition_owner]
            assert row.category is expected_category
        else:
            assert row.disposition_owner == CLOSURE_OWNER


def test_rules_cover_every_frozen_category() -> None:
    assert frozenset(Rule) == {Rule.REAL_SLEEP, Rule.WALL_CLOCK, Rule.UNSEEDED_RANDOM}
