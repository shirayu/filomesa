"""Chat scenario coverage manifest check."""

from __future__ import annotations

import ast
import json
import re
from enum import StrEnum
from pathlib import Path
from typing import NewType

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from scripts.packages.test_quality.repo_root import repo_root
from scripts.packages.test_quality.schema_errors import error_location as _location
from scripts.packages.test_quality.violation import Violation

DEFAULT_MANIFEST_PATH = Path("config/lint/chat-scenario-coverage.json")
ScenarioId = NewType("ScenarioId", str)
EvidenceCaseId = NewType("EvidenceCaseId", str)
REQUIRED_SCENARIO_IDS: frozenset[ScenarioId] = frozenset(
    ScenarioId(value)
    for value in (
        "normal-send-terminal-saved-visible",
        "plain-continue-terminal-canonical-convergence",
        "stop-partial-terminal-saved-visible",
        "regenerate-terminal-saved-visible",
        "resend-terminal-saved-visible",
        "user-edit-submit-terminal-visible",
        "assistant-edit-continue-terminal-replacement",
        "source-delete-continuation-proof",
        "selected-model-stream-action-payload",
    )
)


class ProofLayer(StrEnum):
    PRODUCTION_UI_WIRING = "production_ui_wiring"
    SAME_TAB_VISIBLE_TERMINAL = "same_tab_visible_terminal"
    SETTLED_APPLY = "settled_apply"
    VISIBLE_PROJECTION = "visible_projection"
    CANONICAL_PERSISTENCE = "canonical_persistence"
    SAVED_PROOF = "saved_proof"
    MULTI_TAB_CONVERGENCE = "multi_tab_convergence"
    SOURCE_NON_DUPLICATION = "source_non_duplication"
    SOURCE_DELETE_PROOF = "source_delete_proof"
    RELOAD_PARITY = "reload_parity"
    SIBLING_COUNT = "sibling_count"
    HINT_NOT_CANONICAL_GRAPH = "hint_not_canonical_graph"
    SELECTED_LEAF_PRIORITY = "selected_leaf_priority"
    PRODUCTION_CALLER_WIRING = "production_caller_wiring"
    REQUEST_PAYLOAD = "request_payload"
    METADATA = "metadata"


class EvidencePolicy(StrEnum):
    PRODUCTION_E2E = "production_e2e"
    PRODUCTION_COMPONENT = "production_component"
    FRONTEND_HOOK = "frontend_hook"
    FRONTEND_REDUCER = "frontend_reducer"
    FRONTEND_FACADE = "frontend_facade"
    COMPONENT_PROJECTION = "component_projection"


class E2ePolicy(StrEnum):
    REPRESENTATIVE = "representative"
    NOT_REQUIRED = "not_required"


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    path: Path
    test_name: str = Field(min_length=1)
    case_id: EvidenceCaseId = Field(min_length=1)
    policy: EvidencePolicy
    proof_layers: tuple[ProofLayer, ...] = Field(min_length=1)
    reason: str = Field(min_length=1)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: ScenarioId = Field(min_length=1)
    description: str = Field(min_length=1)
    required_proof_layers: tuple[ProofLayer, ...] = Field(min_length=1)
    e2e_policy: E2ePolicy
    e2e_reason: str | None = None
    evidence: tuple[Evidence, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_e2e_policy(self) -> Scenario:
        if self.e2e_policy is E2ePolicy.NOT_REQUIRED and not self.e2e_reason:
            raise ValueError("not_required E2E policy must include e2e_reason")
        if self.e2e_policy is E2ePolicy.NOT_REQUIRED:
            has_non_e2e_proof = any(evidence.policy is not EvidencePolicy.PRODUCTION_E2E for evidence in self.evidence)
            if not has_non_e2e_proof:
                raise ValueError("not_required E2E policy must include non-E2E evidence")
        if self.e2e_policy is E2ePolicy.REPRESENTATIVE:
            has_production_e2e = any(evidence.policy is EvidencePolicy.PRODUCTION_E2E for evidence in self.evidence)
            if not has_production_e2e:
                raise ValueError("representative E2E policy must include production_e2e evidence")
        return self


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int = 1
    scenarios: tuple[Scenario, ...] = Field(min_length=1)

    @field_validator("version")
    @classmethod
    def _validate_version(cls, value: int) -> int:
        if value != 1:
            raise ValueError("chat scenario coverage manifest version must be 1")
        return value


def run_check(root: Path | None = None, manifest_path: Path = DEFAULT_MANIFEST_PATH) -> list[Violation]:
    """Validate the chat scenario coverage manifest and owning evidence."""
    root_path = root or repo_root()
    manifest_relative_path = _relative_manifest_path(root_path, manifest_path)
    manifest_absolute_path = root_path / manifest_relative_path
    if not manifest_absolute_path.exists():
        return [Violation(manifest_relative_path, 1, 1, "chat scenario coverage manifest is missing")]

    try:
        payload = json.loads(manifest_absolute_path.read_text(encoding="utf-8"))
        manifest = Manifest.model_validate(payload)
    except json.JSONDecodeError as exc:
        return [Violation(manifest_relative_path, exc.lineno, exc.colno, f"invalid JSON: {exc.msg}")]
    except ValidationError as exc:
        return _validation_violations(manifest_relative_path, exc)

    violations: list[Violation] = []
    violations.extend(_missing_required_scenario_violations(manifest_relative_path, manifest))
    violations.extend(_duplicate_scenario_violations(manifest_relative_path, manifest))
    violations.extend(_duplicate_proof_layer_violations(manifest_relative_path, manifest))
    for scenario in manifest.scenarios:
        violations.extend(_scenario_layer_violations(manifest_relative_path, scenario))
        for evidence in scenario.evidence:
            violations.extend(_evidence_violations(root_path, scenario, evidence))
    return violations


def _relative_manifest_path(root: Path, manifest_path: Path) -> Path:
    if not manifest_path.is_absolute():
        return manifest_path
    try:
        return manifest_path.relative_to(root)
    except ValueError:
        return Path(manifest_path.name)


def _missing_required_scenario_violations(path: Path, manifest: Manifest) -> list[Violation]:
    scenario_ids = {scenario.id for scenario in manifest.scenarios}
    missing_ids = sorted(str(scenario_id) for scenario_id in REQUIRED_SCENARIO_IDS - scenario_ids)
    if not missing_ids:
        return []
    return [Violation(path, 1, 1, f"missing required chat scenario ids: {missing_ids}")]


def _validation_violations(path: Path, exc: ValidationError) -> list[Violation]:
    return [
        Violation(
            path,
            1,
            1,
            f"chat scenario coverage manifest schema violation at {_location(error)}: {error['msg']}",
        )
        for error in exc.errors()
    ]


def _duplicate_scenario_violations(path: Path, manifest: Manifest) -> list[Violation]:
    seen: set[ScenarioId] = set()
    violations: list[Violation] = []
    for scenario in manifest.scenarios:
        if scenario.id in seen:
            violations.append(Violation(path, 1, 1, f"duplicate chat scenario id: {scenario.id}"))
        seen.add(scenario.id)
    return violations


def _duplicate_proof_layer_violations(path: Path, manifest: Manifest) -> list[Violation]:
    violations: list[Violation] = []
    for scenario in manifest.scenarios:
        layers = list(scenario.required_proof_layers)
        if len(set(layers)) != len(layers):
            violations.append(Violation(path, 1, 1, f"{scenario.id}: duplicate required proof layer"))
        for evidence in scenario.evidence:
            evidence_layers = list(evidence.proof_layers)
            if len(set(evidence_layers)) != len(evidence_layers):
                violations.append(Violation(path, 1, 1, f"{scenario.id}: duplicate evidence proof layer"))
    return violations


def _scenario_layer_violations(path: Path, scenario: Scenario) -> list[Violation]:
    violations: list[Violation] = []
    provided_layers = {layer for evidence in scenario.evidence for layer in evidence.proof_layers}
    missing_layers = sorted(set(scenario.required_proof_layers) - provided_layers)
    if missing_layers:
        violations.append(Violation(path, 1, 1, f"{scenario.id}: missing evidence for proof layers {missing_layers}"))
    if ProofLayer.PRODUCTION_UI_WIRING in scenario.required_proof_layers and not _has_production_ui_evidence(
        scenario.evidence
    ):
        violations.append(
            Violation(
                path,
                1,
                1,
                f"{scenario.id}: production UI proof must use production_e2e or production_component evidence",
            )
        )
    return violations


def _has_production_ui_evidence(evidence_rows: tuple[Evidence, ...]) -> bool:
    production_policies = {EvidencePolicy.PRODUCTION_E2E, EvidencePolicy.PRODUCTION_COMPONENT}
    return any(
        evidence.policy in production_policies and ProofLayer.PRODUCTION_UI_WIRING in evidence.proof_layers
        for evidence in evidence_rows
    )


def _evidence_violations(root: Path, scenario: Scenario, evidence: Evidence) -> list[Violation]:
    evidence_path = evidence.path
    absolute_path = root / evidence_path
    if evidence_path.is_absolute() or ".." in evidence_path.parts:
        return [Violation(evidence_path, 1, 1, f"{scenario.id}: evidence path must be repository-relative")]
    if not absolute_path.exists():
        return [Violation(evidence_path, 1, 1, f"{scenario.id}: evidence file does not exist")]
    if not absolute_path.is_file():
        return [Violation(evidence_path, 1, 1, f"{scenario.id}: evidence path is not a file")]
    if evidence_path.suffix == ".py":
        return _python_evidence_violations(absolute_path, evidence_path, scenario, evidence)
    return _text_evidence_violations(absolute_path, evidence_path, scenario, evidence)


def _python_evidence_violations(
    absolute_path: Path, evidence_path: Path, scenario: Scenario, evidence: Evidence
) -> list[Violation]:
    try:
        tree = ast.parse(absolute_path.read_text(encoding="utf-8"), filename=str(evidence_path))
    except SyntaxError as exc:
        return [Violation(evidence_path, exc.lineno or 1, exc.offset or 1, f"cannot parse evidence file: {exc.msg}")]

    violations: list[Violation] = []
    test_node = _find_test_function(tree, evidence.test_name)
    if test_node is None:
        violations.append(
            Violation(evidence_path, 1, 1, f"{scenario.id}: evidence test {evidence.test_name} is missing")
        )
        return violations
    if not _has_string_literal(test_node, str(evidence.case_id)):
        violations.append(
            Violation(
                evidence_path,
                1,
                1,
                f"{scenario.id}: evidence case id {evidence.case_id} is missing from test {evidence.test_name}",
            )
        )
    return violations


def _text_evidence_violations(
    absolute_path: Path, evidence_path: Path, scenario: Scenario, evidence: Evidence
) -> list[Violation]:
    text = absolute_path.read_text(encoding="utf-8")
    violations: list[Violation] = []
    test_block = _find_text_test_block(text, evidence.test_name)
    if test_block is None:
        violations.append(
            Violation(evidence_path, 1, 1, f"{scenario.id}: evidence test {evidence.test_name} is missing")
        )
        return violations
    if str(evidence.case_id) not in test_block:
        violations.append(
            Violation(
                evidence_path,
                1,
                1,
                f"{scenario.id}: evidence case id {evidence.case_id} is missing from test {evidence.test_name}",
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


def _find_text_test_block(text: str, name: str) -> str | None:
    # regex: justified - locates a vitest `it(...)`/`test(...)` call opening with the given test name
    pattern = re.compile(rf"\b(?:it|test)\s*\(\s*([\"'`]){re.escape(name)}\1")
    for match in pattern.finditer(text):
        open_index = text.find("(", match.start())
        if open_index == -1:
            continue
        close_index = _find_matching_paren(text, open_index)
        if close_index is not None:
            return text[match.start() : close_index + 1]
    return None


def _find_matching_paren(text: str, open_index: int) -> int | None:
    depth = 0
    quote: str | None = None
    escaped = False
    line_comment = False
    block_comment = False
    index = open_index
    while index < len(text):
        char = text[index]
        next_char = text[index + 1] if index + 1 < len(text) else ""

        if line_comment:
            if char == "\n":
                line_comment = False
            index += 1
            continue

        if block_comment:
            if char == "*" and next_char == "/":
                block_comment = False
                index += 2
                continue
            index += 1
            continue

        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue

        if char == "/" and next_char == "/":
            line_comment = True
            index += 2
            continue
        if char == "/" and next_char == "*":
            block_comment = True
            index += 2
            continue
        if char in {"'", '"', "`"}:
            quote = char
            index += 1
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return None
