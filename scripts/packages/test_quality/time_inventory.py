"""Closed production inventory for the time-dependence lint rule.

The warn-mode checker `time-dependence` reports every non-exempt positive
literal sleep, wall-clock threshold assertion, and unseeded random call it
sees inside Python test functions.  This module owns the reviewed disposition
inventory that closes those production findings: every current finding must
match an inventory row whose disposition keeps it open (source assignment to
the scheduler/supervisor or performance owner), and every row whose
disposition already closed the finding (reasoned exemption, observable
contract test, deletion with independent evidence) must no longer be
reported.  The bidirectional difference between checker output and inventory
rows is the closure contract; the production scan count itself is never the
oracle.

Rows outside the scheduler/supervisor and performance owner scope cannot
stay open: their disposition must be closed by this inventory, so unresolved
findings never drift implicitly into the error-promotion task.  The frozen
`time_dependence` checker is never modified here; closed exemption rows are
backed by reasoned `lint:` comments in the reported source lines, and closed
observable-contract rows by tests rewritten to drop the real-time dependence.
"""

from __future__ import annotations

import ast
import json
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.schema_errors import error_location as _location
from scripts.packages.test_quality.time_dependence import run_check as time_dependence_findings
from scripts.packages.test_quality.violation import Violation

DEFAULT_INVENTORY_PATH = Path("config/lint/time-dependence-inventory.json")
INVENTORY_ID = "time-dependence-production-inventory"
MODULE_LEVEL_IDENTITY = "<module-level>"
TESTS_DIR_NAME = "tests"


class Rule(StrEnum):
    """The finding categories the frozen time-dependence checker reports."""

    REAL_SLEEP = "real-sleep"
    WALL_CLOCK = "wall-clock"
    UNSEEDED_RANDOM = "unseeded-random"


class Category(StrEnum):
    """The reviewed classification buckets for time-dependence findings."""

    SCHEDULER_SUPERVISOR_STATE_WAIT = "scheduler_supervisor_state_wait"
    PERFORMANCE_WALL_CLOCK = "performance_wall_clock"
    REAL_DB_RACE_CONVERGENCE = "real_db_race_convergence"
    PROVIDER_LIFECYCLE_CLEANUP = "provider_lifecycle_cleanup"
    SIMPLE_TIMING = "simple_timing"


class Disposition(StrEnum):
    """How a production finding was closed.

    `SOURCE_ASSIGNMENT` keeps the finding open under another active task and
    is the only disposition that must still appear in checker output; every
    other disposition is closed and must not be reported any more.
    """

    SOURCE_ASSIGNMENT = "source_assignment"
    REASONED_EXEMPTION = "reasoned_exemption"
    OBSERVABLE_CONTRACT_TEST = "observable_contract_test"
    DELETION_WITH_INDEPENDENT_EVIDENCE = "deletion_with_independent_evidence"


CLOSED_DISPOSITIONS = frozenset(
    {
        Disposition.REASONED_EXEMPTION,
        Disposition.OBSERVABLE_CONTRACT_TEST,
        Disposition.DELETION_WITH_INDEPENDENT_EVIDENCE,
    }
)

CLOSURE_OWNER = "time-dependence-production-inventory-closure"
_SOURCE_ASSIGNMENT_CATEGORIES: dict[str, Category] = {
    "scheduler-supervisor-controlled-time-tests": Category.SCHEDULER_SUPERVISOR_STATE_WAIT,
    "performance-test-runner-isolation-contract-revision": Category.PERFORMANCE_WALL_CLOCK,
}

_RULE_BY_MESSAGE_PREFIX: tuple[tuple[str, Rule], ...] = (
    ("real sleep with a positive literal", Rule.REAL_SLEEP),
    ("wall-clock elapsed/duration threshold assertion", Rule.WALL_CLOCK),
    ("unseeded random call", Rule.UNSEEDED_RANDOM),
)


class InventoryRow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    row_id: str = Field(min_length=1)
    rule: Rule
    category: Category
    path: str = Field(min_length=1)
    test_identity: str = Field(min_length=1)
    disposition: Disposition
    disposition_owner: str = Field(min_length=1)
    proof: str = Field(min_length=1)
    promotion_eligible: bool

    @property
    def finding_expected(self) -> bool:
        """Return True while the row's finding must still be reported."""
        return self.disposition is Disposition.SOURCE_ASSIGNMENT


class Inventory(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int = 1
    inventory_id: str = Field(min_length=1)
    rows: tuple[InventoryRow, ...] = Field(min_length=1)


def expected_row_id(rule: Rule | str, path: str, test_identity: str) -> str:
    """Return the canonical row identity derived from the finding coordinates."""
    return f"{rule}|{path}|{test_identity}"


def run_check(root: Path | None = None, inventory_path: Path = DEFAULT_INVENTORY_PATH) -> list[Violation]:
    """Fail every drift between time-dependence findings and the closed inventory."""
    root_path = root or repo_root()
    manifest_relative_path = inventory_path
    if manifest_relative_path.is_absolute():
        try:
            manifest_relative_path = manifest_relative_path.relative_to(root_path)
        except ValueError:
            manifest_relative_path = Path(inventory_path.name)
    inventory, violations = _load_inventory(root_path, manifest_relative_path)
    if inventory is None:
        return violations

    violations.extend(_row_violations(manifest_relative_path, inventory))
    actual, unclassified = _actual_findings(root_path)
    violations.extend(unclassified)

    for row in inventory.rows:
        if row.finding_expected and row.row_id not in actual:
            violations.append(
                Violation(
                    manifest_relative_path,
                    1,
                    1,
                    f"stale source assignment {row.row_id}: "
                    f"time-dependence no longer reports {row.path} {row.test_identity}",
                )
            )
    closed_ids = {row.row_id for row in inventory.rows if not row.finding_expected}
    present_ids = {row.row_id for row in inventory.rows if row.finding_expected}
    for row_id, violation in sorted(actual.items()):
        if row_id in present_ids:
            continue
        if row_id in closed_ids:
            violations.append(
                Violation(
                    violation.path,
                    violation.line,
                    violation.column,
                    f"closed inventory row is reported again: {row_id}",
                )
            )
            continue
        violations.append(
            Violation(
                violation.path,
                violation.line,
                violation.column,
                f"untriaged time-dependence finding {row_id}; add a closed inventory row to {manifest_relative_path}",
            )
        )
    return violations


def _load_inventory(root: Path, relative_path: Path) -> tuple[Inventory | None, list[Violation]]:
    absolute_path = root / relative_path
    if not absolute_path.exists():
        return None, [Violation(relative_path, 1, 1, "time-dependence inventory is missing")]
    try:
        payload = json.loads(absolute_path.read_text(encoding="utf-8"))
        inventory = Inventory.model_validate(payload)
    except json.JSONDecodeError as exc:
        return None, [Violation(relative_path, exc.lineno, exc.colno, f"invalid JSON: {exc.msg}")]
    except ValidationError as exc:
        return None, [
            Violation(relative_path, 1, 1, f"inventory schema violation at {_location(error)}: {error['msg']}")
            for error in exc.errors()
        ]
    if inventory.inventory_id != INVENTORY_ID:
        return None, [
            Violation(
                relative_path,
                1,
                1,
                f"inventory_id must be {INVENTORY_ID}, got {inventory.inventory_id}",
            )
        ]
    return inventory, []


def _row_violations(path: Path, inventory: Inventory) -> list[Violation]:
    violations: list[Violation] = []
    seen_row_ids: set[str] = set()
    for row in inventory.rows:
        if row.row_id in seen_row_ids:
            violations.append(Violation(path, 1, 1, f"duplicate inventory row id: {row.row_id}"))
        seen_row_ids.add(row.row_id)
        canonical = expected_row_id(row.rule, row.path, row.test_identity)
        if row.row_id != canonical:
            violations.append(Violation(path, 1, 1, f"row id {row.row_id} does not match finding identity {canonical}"))
        if row.promotion_eligible is not (row.disposition in CLOSED_DISPOSITIONS):
            violations.append(
                Violation(
                    path,
                    1,
                    1,
                    f"row {row.row_id}: promotion_eligible must be "
                    f"{row.disposition in CLOSED_DISPOSITIONS} for disposition {row.disposition}",
                )
            )
        row_path = Path(row.path)
        if row_path.is_absolute() or ".." in row_path.parts:
            violations.append(Violation(path, 1, 1, f"row {row.row_id}: path must be repository-relative"))
        violations.extend(_ownership_violations(path, row))
    return violations


def _ownership_violations(path: Path, row: InventoryRow) -> list[Violation]:
    if row.disposition is Disposition.SOURCE_ASSIGNMENT:
        expected_category = _SOURCE_ASSIGNMENT_CATEGORIES.get(row.disposition_owner)
        if expected_category is None:
            owners = ", ".join(sorted(_SOURCE_ASSIGNMENT_CATEGORIES))
            return [
                Violation(
                    path,
                    1,
                    1,
                    f"row {row.row_id}: source assignment owner must be one of {owners}; "
                    "every other finding must be closed by this inventory",
                )
            ]
        if row.category is not expected_category:
            return [
                Violation(
                    path,
                    1,
                    1,
                    f"row {row.row_id}: category {row.category} does not match "
                    f"owner {row.disposition_owner} (expected {expected_category})",
                )
            ]
        return []
    if row.disposition_owner != CLOSURE_OWNER:
        return [
            Violation(
                path,
                1,
                1,
                f"row {row.row_id}: closed disposition owner must be {CLOSURE_OWNER}, got {row.disposition_owner}",
            )
        ]
    return []


def _actual_findings(root: Path) -> tuple[dict[str, Violation], list[Violation]]:
    """Map every current time-dependence finding to its canonical row id key.

    The frozen checker renders paths relative to the repository root in
    production but relative to the scanned `tests` directory when the root is
    a fixture; `_repository_relative` normalizes both to `tests/...`.
    """
    parse_cache: dict[Path, ast.Module | None] = {}
    actual: dict[str, Violation] = {}
    unclassified: list[Violation] = []
    for finding in time_dependence_findings(root / TESTS_DIR_NAME):
        path = _repository_relative(finding.path)
        normalized = Violation(path, finding.line, finding.column, finding.message)
        rule = _rule_for_message(finding.message)
        if rule is None:
            unclassified.append(
                Violation(
                    path,
                    finding.line,
                    finding.column,
                    f"unclassifiable time-dependence finding: {finding.message}",
                )
            )
            continue
        identity = _finding_identity(root, path, finding.line, parse_cache)
        actual[expected_row_id(rule, str(path), identity)] = normalized
    return actual, unclassified


def _repository_relative(path: Path) -> Path:
    if path.parts[:1] == (TESTS_DIR_NAME,):
        return path
    return Path(TESTS_DIR_NAME) / path


def _rule_for_message(message: str) -> Rule | None:
    for prefix, rule in _RULE_BY_MESSAGE_PREFIX:
        if message.startswith(prefix):
            return rule
    return None


_ScopeNode = ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


def _finding_identity(root: Path, relative_path: Path, line: int, cache: dict[Path, ast.Module | None]) -> str:
    """Return the dotted scope path enclosing ``line`` (outermost first)."""
    parsed = cache.get(relative_path)
    if parsed is None and relative_path not in cache:
        parsed = _parse_tree(root / relative_path)
        cache[relative_path] = parsed
    if parsed is None:
        return MODULE_LEVEL_IDENTITY
    scopes = [
        node
        for node in ast.walk(parsed)
        if isinstance(node, _ScopeNode) and node.lineno <= line <= (node.end_lineno or node.lineno)
    ]
    if not scopes:
        return MODULE_LEVEL_IDENTITY
    scopes.sort(key=lambda node: (-_span(node), node.lineno))
    return ".".join(node.name for node in scopes)


def _span(node: _ScopeNode) -> int:
    return (node.end_lineno or node.lineno) - node.lineno


def _parse_tree(absolute_path: Path) -> ast.Module | None:
    try:
        return ast.parse(absolute_path.read_text(encoding="utf-8"), filename=str(absolute_path))
    except SyntaxError, OSError:
        return None
