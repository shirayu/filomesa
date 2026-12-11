"""Closed production inventory for the assertion-quality lint rules.

The warn-mode checkers `trivial-assert`, `assertion-present` (Python) and
`trivial-assert:ts` (TypeScript) report every non-exempt finding they see.
This module owns the reviewed disposition inventory that closes those
production findings: every current finding must match an inventory row whose
disposition keeps it open (source assignment), and every row whose disposition
already closed the finding (reasoned exemption, observable contract test,
deletion with independent evidence) must no longer be reported.  The
bidirectional difference between checker output and inventory rows is the
closure contract; the production scan count itself is never the oracle.

The TypeScript rule slice of the same inventory artifact is enforced by
`scripts/packages/test_quality/assertion_inventory.ts`; the schema of the
whole artifact (all three rules) is validated here.
"""

from __future__ import annotations

import ast
import json
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from scripts.packages.test_quality.assertion_present import run_check as assertion_present_findings
from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.schema_errors import error_location as _location
from scripts.packages.test_quality.trivial_assert import run_check as trivial_assert_findings
from scripts.packages.test_quality.violation import Violation

DEFAULT_INVENTORY_PATH = Path("config/lint/assertion-quality-inventory.json")
INVENTORY_ID = "assertion-quality-production-inventory"
MODULE_LEVEL_IDENTITY = "<module-level>"


class Rule(StrEnum):
    """The three assertion-quality lint rules the inventory closes."""

    TRIVIAL_ASSERT = "trivial-assert"
    ASSERTION_PRESENT = "assertion-present"
    TRIVIAL_EXPECT = "trivial-assert:ts"


PYTHON_RULES = frozenset({Rule.TRIVIAL_ASSERT, Rule.ASSERTION_PRESENT})
TYPESCRIPT_RULES = frozenset({Rule.TRIVIAL_EXPECT})


class Disposition(StrEnum):
    """How a production finding was closed.

    `SOURCE_ASSIGNMENT` keeps the finding open under another active task and is
    the only disposition that must still appear in checker output; every other
    disposition is closed and must not be reported any more.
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


class InventoryRow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    row_id: str = Field(min_length=1)
    rule: Rule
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
    """Fail every drift between assertion-quality findings and the closed inventory."""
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
    python_rows = [row for row in inventory.rows if row.rule in PYTHON_RULES]
    actual = _actual_python_findings(root_path)

    for row in python_rows:
        if row.finding_expected and row.row_id not in actual:
            violations.append(
                Violation(
                    manifest_relative_path,
                    1,
                    1,
                    f"stale source assignment {row.row_id}: "
                    f"{row.rule} no longer reports {row.path} {row.test_identity}",
                )
            )
    closed_ids = {row.row_id for row in python_rows if not row.finding_expected}
    present_ids = {row.row_id for row in python_rows if row.finding_expected}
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
                f"untriaged assertion-quality finding {row_id}; add a closed inventory row to {manifest_relative_path}",
            )
        )
    return violations


def _load_inventory(root: Path, relative_path: Path) -> tuple[Inventory | None, list[Violation]]:
    absolute_path = root / relative_path
    if not absolute_path.exists():
        return None, [Violation(relative_path, 1, 1, "assertion quality inventory is missing")]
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
    return violations


def _actual_python_findings(root: Path) -> dict[str, Violation]:
    """Map every current Python rule finding to its canonical row id key."""
    findings: list[tuple[Rule, Violation]] = [
        (Rule.TRIVIAL_ASSERT, violation) for violation in trivial_assert_findings(root)
    ]
    findings.extend((Rule.ASSERTION_PRESENT, violation) for violation in assertion_present_findings(root))
    parse_cache: dict[Path, tuple[ast.Module, dict[ast.AST, ast.AST]] | None] = {}
    actual: dict[str, Violation] = {}
    for rule, violation in findings:
        identity = _finding_identity(root, violation, parse_cache)
        actual[expected_row_id(rule, str(violation.path), identity)] = violation
    return actual


def _finding_identity(
    root: Path,
    violation: Violation,
    cache: dict[Path, tuple[ast.Module, dict[ast.AST, ast.AST]] | None],
) -> str:
    parsed = cache.get(violation.path)
    if parsed is None and violation.path not in cache:
        parsed = _parse_with_parents(root / violation.path)
        cache[violation.path] = parsed
    if parsed is None:
        return MODULE_LEVEL_IDENTITY
    tree, parents = parsed
    innermost: ast.FunctionDef | ast.AsyncFunctionDef | None = None
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        end_line = node.end_lineno or node.lineno
        if not (node.lineno <= violation.line <= end_line):
            continue
        if innermost is None or _span(node) < _span(innermost):
            innermost = node
    if innermost is None:
        return MODULE_LEVEL_IDENTITY
    parent = parents.get(innermost)
    if isinstance(parent, ast.ClassDef):
        return f"{parent.name}.{innermost.name}"
    return innermost.name


def _span(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    return (node.end_lineno or node.lineno) - node.lineno


def _parse_with_parents(absolute_path: Path) -> tuple[ast.Module, dict[ast.AST, ast.AST]] | None:
    try:
        tree = ast.parse(absolute_path.read_text(encoding="utf-8"), filename=str(absolute_path))
    except SyntaxError, OSError:
        return None
    parents: dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    return tree, parents
