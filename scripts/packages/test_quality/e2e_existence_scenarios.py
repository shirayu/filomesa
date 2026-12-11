"""Closed scenario inventory for the E2E fail-closed existence helper migration.

The manifest (``config/lint/e2e-existence-scenarios.json``) pins every reviewed
soft-locator scenario row together with its stable selectors and disposition.
The check proves the inventory is closed in both directions:

- every manifest row matches its recorded disposition evidence (migrated rows
  call the fail-closed existence helpers on their pinned stable selectors,
  deleted rows are gone, security-handoff rows carry the reasoned
  ``allow-soft-locator`` exemption owned by the handoff task, and resolved
  security rows call the negative authorization oracle with their pinned URL,
  privileged selector, and required login redirect); and
- the live soft-locator fall-through inventory reports nothing outside the
  manifest, so no unregistered fall-through can reappear silently.
"""

from __future__ import annotations

import ast
import json
from enum import StrEnum
from pathlib import Path
from typing import TypeGuard

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from scripts.packages.test_quality.e2e_security_oracles import (
    SecurityScenarioId,
)
from scripts.packages.test_quality.e2e_security_oracles import (
    evidence_violations as security_evidence_violations,
)
from scripts.packages.test_quality.e2e_security_oracles import inventory_violations as security_inventory_violations
from scripts.packages.test_quality.e2e_soft_locator import run_check as soft_locator_run_check
from scripts.packages.test_quality.exemption import line_allows_rule, parse_python_exemption
from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.schema_errors import error_location as _location
from scripts.packages.test_quality.violation import Violation

DEFAULT_MANIFEST_PATH = Path("config/lint/e2e-existence-scenarios.json")
SOFT_LOCATOR_EXEMPTION = "allow-soft-locator"
_EXISTENCE_HELPERS = frozenset({"expect_any_attached", "expect_any_visible"})
_DENIAL_HELPER = "expect_denied"


class Disposition(StrEnum):
    MIGRATED = "migrated"
    DELETED = "deleted"
    SECURITY_HANDOFF = "security_handoff"
    SECURITY_RESOLVED = "security_resolved"


class ScenarioRow(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario_id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    path: Path
    test_function: str = Field(min_length=1)
    disposition: Disposition
    stable_selectors: tuple[str, ...] = ()
    handoff_owner: str | None = None
    security_scenario: SecurityScenarioId | None = None
    forbidden_url_part: str | None = None
    required_redirect_url_part: str | None = None
    reason: str = Field(min_length=1)


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int = 1
    scenarios: tuple[ScenarioRow, ...] = Field(min_length=1)

    @field_validator("version")
    @classmethod
    def _validate_version(cls, value: int) -> int:
        if value != 1:
            raise ValueError("e2e existence scenario manifest version must be 1")
        return value


def run_check(root: Path | None = None, manifest_path: Path = DEFAULT_MANIFEST_PATH) -> list[Violation]:
    """Validate the closed E2E existence scenario inventory and its live closure."""
    root_path = root or repo_root()
    manifest_relative_path = manifest_path
    if manifest_relative_path.is_absolute():
        try:
            manifest_relative_path = manifest_relative_path.relative_to(root_path)
        except ValueError:
            manifest_relative_path = Path(manifest_path.name)
    manifest_absolute_path = root_path / manifest_relative_path
    if not manifest_absolute_path.exists():
        return [
            Violation(
                manifest_relative_path,
                1,
                1,
                "e2e existence scenario manifest is missing",
            )
        ]

    try:
        payload = json.loads(manifest_absolute_path.read_text(encoding="utf-8"))
        manifest = Manifest.model_validate(payload)
    except json.JSONDecodeError as exc:
        return [Violation(manifest_relative_path, exc.lineno, exc.colno, f"invalid JSON: {exc.msg}")]
    except ValidationError as exc:
        return _validation_violations(manifest_relative_path, exc)

    violations: list[Violation] = []
    violations.extend(_duplicate_scenario_violations(manifest_relative_path, manifest))
    if manifest_path == DEFAULT_MANIFEST_PATH:
        violations.extend(_security_scenario_inventory_violations(manifest_relative_path, manifest))
    for row in manifest.scenarios:
        violations.extend(_row_violations(root_path, row))

    for live in soft_locator_run_check(root_path):
        violations.append(
            Violation(
                live.path,
                live.line,
                live.column,
                "soft-locator fall-through is not registered in the closed existence scenario inventory: "
                f"{live.message}",
            )
        )
    return violations


def _validation_violations(path: Path, exc: ValidationError) -> list[Violation]:
    return [
        Violation(
            path,
            1,
            1,
            f"e2e existence scenario manifest schema violation at {_location(error)}: {error['msg']}",
        )
        for error in exc.errors()
    ]


def _duplicate_scenario_violations(path: Path, manifest: Manifest) -> list[Violation]:
    seen: set[str] = set()
    violations: list[Violation] = []
    for row in manifest.scenarios:
        if row.scenario_id in seen:
            violations.append(Violation(path, 1, 1, f"duplicate e2e existence scenario id: {row.scenario_id}"))
        seen.add(row.scenario_id)
    return violations


def _security_scenario_inventory_violations(path: Path, manifest: Manifest) -> list[Violation]:
    actual = [row.security_scenario for row in manifest.scenarios if row.disposition is Disposition.SECURITY_RESOLVED]
    return security_inventory_violations(path, actual)


def _row_violations(root: Path, row: ScenarioRow) -> list[Violation]:
    violations: list[Violation] = []
    if row.disposition is Disposition.SECURITY_HANDOFF:
        if not row.handoff_owner:
            violations.append(
                Violation(row.path, 1, 1, f"{row.scenario_id}: security handoff requires a handoff owner")
            )
        if row.stable_selectors:
            violations.append(
                Violation(
                    row.path,
                    1,
                    1,
                    f"{row.scenario_id}: security handoff rows must not pin stable selectors "
                    "before the handoff task migrates them",
                )
            )
    elif row.handoff_owner:
        violations.append(
            Violation(row.path, 1, 1, f"{row.scenario_id}: only security handoff rows may name a handoff owner")
        )
    if row.disposition in {Disposition.MIGRATED, Disposition.SECURITY_RESOLVED} and not row.stable_selectors:
        violations.append(
            Violation(row.path, 1, 1, f"{row.scenario_id}: migrated rows must pin at least one stable selector")
        )
    if row.disposition is Disposition.SECURITY_RESOLVED:
        if row.security_scenario is None:
            violations.append(
                Violation(row.path, 1, 1, f"{row.scenario_id}: resolved security row needs a security scenario id")
            )
        if not row.forbidden_url_part:
            violations.append(
                Violation(row.path, 1, 1, f"{row.scenario_id}: resolved security row needs a forbidden URL part")
            )
    elif (
        row.security_scenario is not None
        or row.forbidden_url_part is not None
        or row.required_redirect_url_part is not None
    ):
        violations.append(
            Violation(
                row.path, 1, 1, f"{row.scenario_id}: only resolved security rows may declare security oracle evidence"
            )
        )

    evidence_path = row.path
    absolute_path = root / evidence_path
    if evidence_path.is_absolute() or ".." in evidence_path.parts:
        return [Violation(evidence_path, 1, 1, f"{row.scenario_id}: evidence path must be repository-relative")]

    if row.disposition is Disposition.DELETED:
        if absolute_path.exists():
            violations.extend(_deleted_row_violations(root, row, absolute_path))
        return violations

    if not absolute_path.exists():
        return [Violation(evidence_path, 1, 1, f"{row.scenario_id}: evidence file does not exist")]
    if not absolute_path.is_file():
        return [Violation(evidence_path, 1, 1, f"{row.scenario_id}: evidence path is not a file")]
    try:
        source = absolute_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(evidence_path))
    except SyntaxError as exc:
        return [Violation(evidence_path, exc.lineno or 1, exc.offset or 1, f"cannot parse evidence file: {exc.msg}")]

    function = _find_test_function(tree, row.test_function)
    if function is None:
        return [
            Violation(
                evidence_path,
                1,
                1,
                f"{row.scenario_id}: evidence test function {row.test_function} is missing",
            )
        ]
    if row.disposition is Disposition.MIGRATED:
        violations.extend(_migrated_row_violations(evidence_path, row, function))
    elif row.disposition is Disposition.SECURITY_HANDOFF:
        violations.extend(_handoff_row_violations(evidence_path, row, function, source.splitlines()))
    else:
        violations.extend(_resolved_security_row_violations(evidence_path, row, function))
    return violations


def _deleted_row_violations(root: Path, row: ScenarioRow, absolute_path: Path) -> list[Violation]:
    if not absolute_path.is_file():
        return [Violation(row.path, 1, 1, f"{row.scenario_id}: evidence path is not a file")]
    try:
        tree = ast.parse(absolute_path.read_text(encoding="utf-8"), filename=str(row.path))
    except SyntaxError as exc:
        return [Violation(row.path, exc.lineno or 1, exc.offset or 1, f"cannot parse evidence file: {exc.msg}")]
    if _find_test_function(tree, row.test_function) is not None:
        return [
            Violation(
                row.path,
                1,
                1,
                f"{row.scenario_id}: deleted scenario still defines test function {row.test_function}",
            )
        ]
    return []


def _migrated_row_violations(
    path: Path, row: ScenarioRow, function: ast.FunctionDef | ast.AsyncFunctionDef
) -> list[Violation]:
    violations: list[Violation] = []
    candidate_selectors = _existence_helper_candidate_selectors(function)
    for selector in row.stable_selectors:
        if selector not in candidate_selectors:
            violations.append(
                Violation(
                    path,
                    function.lineno,
                    function.col_offset + 1,
                    f"{row.scenario_id}: stable selector {selector} is missing from {row.test_function}",
                )
            )
    if not _calls_existence_helper(function):
        violations.append(
            Violation(
                path,
                function.lineno,
                function.col_offset + 1,
                f"{row.scenario_id}: {row.test_function} must call a fail-closed existence helper "
                "(expect_any_attached or expect_any_visible)",
            )
        )
    return violations


def _existence_helper_candidate_selectors(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    selectors: set[str] = set()
    for node in ast.walk(function):
        if not _is_existence_helper_call(node):
            continue
        if len(node.args) < 2:
            continue
        selectors.update(_test_id_selectors(node.args[1]))
    return selectors


def _test_id_selectors(node: ast.AST) -> set[str]:
    return {
        call.args[0].value
        for call in ast.walk(node)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "get_by_test_id"
        and call.args
        and isinstance(call.args[0], ast.Constant)
        and isinstance(call.args[0].value, str)
    }


def _handoff_row_violations(
    path: Path,
    row: ScenarioRow,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    lines: list[str],
) -> list[Violation]:
    end_lineno = function.end_lineno or function.lineno
    body_lines = lines[function.lineno - 1 : end_lineno]
    if not any(line_allows_rule(parse_python_exemption(line), SOFT_LOCATOR_EXEMPTION) for line in body_lines):
        return [
            Violation(
                path,
                function.lineno,
                function.col_offset + 1,
                f"{row.scenario_id}: security handoff must carry a reasoned "
                f"`# lint: {SOFT_LOCATOR_EXEMPTION} - <reason>` exemption until {row.handoff_owner} closes it",
            )
        ]
    return []


def _resolved_security_row_violations(
    path: Path, row: ScenarioRow, function: ast.FunctionDef | ast.AsyncFunctionDef
) -> list[Violation]:
    return security_evidence_violations(
        path,
        function,
        scenario_id=row.scenario_id,
        stable_selectors=row.stable_selectors,
        forbidden_url_part=row.forbidden_url_part,
        required_redirect_url_part=row.required_redirect_url_part,
    )


def _calls_existence_helper(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(_is_existence_helper_call(node) for node in ast.walk(function))


def _is_existence_helper_call(node: ast.AST) -> TypeGuard[ast.Call]:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _EXISTENCE_HELPERS


def _find_test_function(tree: ast.AST, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    for statement in getattr(tree, "body", ()):
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef) and statement.name == name:
            return statement
        if isinstance(statement, ast.ClassDef):
            for method in statement.body:
                if isinstance(method, ast.FunctionDef | ast.AsyncFunctionDef) and method.name == name:
                    return method
    return None
