"""Backend persistence scenario coverage contract check."""

from __future__ import annotations

import ast
import json
from enum import StrEnum
from pathlib import Path
from typing import NewType

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.schema_errors import error_location as _location
from scripts.packages.test_quality.violation import Violation

DEFAULT_MANIFEST_PATH = Path("config/lint/backend-persistence-scenarios.json")
ScenarioId = NewType("ScenarioId", str)
EvidenceCaseId = NewType("EvidenceCaseId", str)


class ProofLayer(StrEnum):
    REAL_DB_INTEGRATION = "real_db_integration"
    OWNER_SCOPED_REPOSITORY_DELETE = "owner_scoped_repository_delete"
    INDEPENDENT_SQL_STATE_ASSERTION = "independent_sql_state_assertion"


class EvidencePolicy(StrEnum):
    INTEGRATION = "integration"


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    path: Path
    test_function: str = Field(min_length=1)
    case_id: EvidenceCaseId = Field(min_length=1)
    policy: EvidencePolicy
    reason: str = Field(min_length=1)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: ScenarioId = Field(min_length=1)
    description: str = Field(min_length=1)
    required_proof_layers: tuple[ProofLayer, ...] = Field(min_length=1)
    evidence: tuple[Evidence, ...] = Field(min_length=1)


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int = 1
    scenarios: tuple[Scenario, ...] = Field(min_length=1)

    @field_validator("version")
    @classmethod
    def _validate_version(cls, value: int) -> int:
        if value != 1:
            raise ValueError("backend persistence scenario manifest version must be 1")
        return value


def run_check(root: Path | None = None, manifest_path: Path = DEFAULT_MANIFEST_PATH) -> list[Violation]:
    """Validate the backend persistence scenario manifest and owning evidence."""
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
                "backend persistence scenario manifest is missing",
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
    violations.extend(_duplicate_proof_layer_violations(manifest_relative_path, manifest))
    for scenario in manifest.scenarios:
        for evidence in scenario.evidence:
            violations.extend(_evidence_violations(root_path, scenario, evidence))
    return violations


def _validation_violations(path: Path, exc: ValidationError) -> list[Violation]:
    return [
        Violation(
            path,
            1,
            1,
            f"backend persistence scenario manifest schema violation at {_location(error)}: {error['msg']}",
        )
        for error in exc.errors()
    ]


def _duplicate_scenario_violations(path: Path, manifest: Manifest) -> list[Violation]:
    seen: set[ScenarioId] = set()
    violations: list[Violation] = []
    for scenario in manifest.scenarios:
        if scenario.id in seen:
            violations.append(Violation(path, 1, 1, f"duplicate backend persistence scenario id: {scenario.id}"))
        seen.add(scenario.id)
    return violations


def _duplicate_proof_layer_violations(path: Path, manifest: Manifest) -> list[Violation]:
    violations: list[Violation] = []
    for scenario in manifest.scenarios:
        layers = list(scenario.required_proof_layers)
        if len(set(layers)) != len(layers):
            violations.append(Violation(path, 1, 1, f"{scenario.id}: duplicate required proof layer"))
    return violations


def _evidence_violations(root: Path, scenario: Scenario, evidence: Evidence) -> list[Violation]:
    violations: list[Violation] = []
    evidence_path = evidence.path
    absolute_path = root / evidence_path
    if evidence_path.is_absolute() or ".." in evidence_path.parts:
        return [
            Violation(
                evidence_path,
                1,
                1,
                f"{scenario.id}: evidence path must be repository-relative",
            )
        ]
    if not absolute_path.exists():
        return [
            Violation(
                evidence_path,
                1,
                1,
                f"{scenario.id}: evidence file does not exist",
            )
        ]
    if not absolute_path.is_file():
        return [
            Violation(
                evidence_path,
                1,
                1,
                f"{scenario.id}: evidence path is not a file",
            )
        ]
    try:
        tree = ast.parse(absolute_path.read_text(encoding="utf-8"), filename=str(evidence_path))
    except SyntaxError as exc:
        return [Violation(evidence_path, exc.lineno or 1, exc.offset or 1, f"cannot parse evidence file: {exc.msg}")]

    test_function = _find_test_function(tree, evidence.test_function)
    if test_function is None:
        violations.append(
            Violation(
                evidence_path,
                1,
                1,
                f"{scenario.id}: evidence test function {evidence.test_function} is missing",
            )
        )
    if not _has_string_literal(tree, str(evidence.case_id)):
        violations.append(
            Violation(
                evidence_path,
                1,
                1,
                f"{scenario.id}: evidence case id {evidence.case_id} is missing",
            )
        )
    return violations


def _find_test_function(tree: ast.AST, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == name:
            return node
    return None


def _has_string_literal(tree: ast.AST, expected: str) -> bool:
    return any(isinstance(node, ast.Constant) and node.value == expected for node in ast.walk(tree))
