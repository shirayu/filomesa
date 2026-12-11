"""Guard scripts contract models against regressing to plain primitive fields.

`scripts/packages/semantic_types/models.py` and
`scripts/packages/closed_contract_widening/required_scenario_models.py` define
contract-critical fields (scenario ids, semantic type policy category/owner/parser/etc.)
as `NewType`-backed `Annotated[...]` field aliases or `StrEnum`, not plain `str` /
`list[str]` / `dict[str, ...]`. This check fails if a future edit widens one of those
fields back to an unmeaning primitive annotation, since neither ruff, pyright, nor tsc
can express "these two `str` fields carry different contracts."
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from filomesa.infrastructure.console import rich_console

DEFAULT_SEMANTIC_TYPES_MODELS_PATH = Path("scripts/packages/semantic_types/models.py")
DEFAULT_REQUIRED_SCENARIO_MODELS_PATH = Path("scripts/packages/closed_contract_widening/required_scenario_models.py")


class FieldExpectation(BaseModel):
    model_config = ConfigDict(frozen=True)

    allowed_annotations: frozenset[str]
    primitive_reason: str | None = None


def _semantic(*annotations: str) -> FieldExpectation:
    return FieldExpectation(allowed_annotations=frozenset(annotations))


def _primitive(annotation: str, *, reason: str) -> FieldExpectation:
    return FieldExpectation(allowed_annotations=frozenset({annotation}), primitive_reason=reason)


# class name -> {field name: allowed annotation source strings (ast.unparse output)}
SEMANTIC_TYPES_EXPECTED_FIELDS: dict[str, dict[str, FieldExpectation]] = {
    "NameMatcher": {
        "kind": _semantic("NameMatcherKind"),
        "value": _primitive("str", reason="matcher payload text is validated by Pydantic and consumed as text"),
        "require_longer_than": _primitive("int", reason="matcher threshold is numeric policy data"),
    },
    "IdentifierPolicy": {
        "category": _semantic("SemanticTypeCategoryField"),
        "names": _semantic("list[SemanticIdentifierNameField]"),
        "matchers": _semantic("Annotated[list[NameMatcher], Field(default_factory=list)]"),
        "python_type": _semantic("PythonTypeNameField"),
        "typescript_type": _semantic("TypeScriptTypeNameField"),
        "runtime": _semantic("RuntimeRepresentation"),
        "owner": _semantic("SemanticPolicyOwnerField"),
        "parser": _semantic("SemanticPolicyParserField"),
        "boundaries": _semantic("list[SemanticPolicyBoundaryField]"),
        "generate_frontend_brand": _primitive("bool", reason="brand generation is a binary policy switch"),
        "decision_notes": _primitive("list[str]", reason="human-readable policy rationale is plain text"),
        "enforcement_scope": _semantic("list[EnforcementTarget]"),
        "frontend_enforcement": _semantic("FrontendEnforcementMode"),
    },
    "ForbiddenFrontendTypeRelation": {
        "from_type": _semantic("TypeScriptTypeNameField"),
        "to_type": _semantic("TypeScriptTypeNameField"),
        "diagnostic_code": _semantic("SemanticDiagnosticCodeField"),
        "message": _semantic("FrontendRelationMessageField"),
    },
    "BackendAllowedContext": {
        "kind": _semantic("BackendAllowedContextKind"),
        "exact": _semantic("SemanticIdentifierNameField"),
    },
    "BackendStructuredContext": {
        "kind": _semantic("BackendStructuredContextKind"),
        "names": _semantic("list[SemanticIdentifierNameField]"),
    },
    "ExemptionReasonPolicy": {
        "minimum_length": _primitive("int", reason="minimum exemption reason length is numeric policy data"),
        "forbidden_terms": _semantic("list[ForbiddenExemptionTermField]"),
    },
    "FrontendExemptionBudget": {
        "max_total": _primitive("int", reason="maximum exemption budget is numeric policy data"),
        "by_reason": _semantic("dict[ExemptionReasonField, int]"),
    },
    "SemanticTypesPolicy": {
        "schema_version": _primitive("int", reason="schema version is numeric compatibility metadata"),
        "unregistered_id_matchers": _semantic("Annotated[list[NameMatcher], Field(default_factory=list)]"),
        "excluded_name_matchers": _semantic("Annotated[list[NameMatcher], Field(default_factory=list)]"),
        "diagnostic_codes": _semantic("dict[SemanticDiagnosticCodeField, str]"),
        "identifiers": _semantic("list[IdentifierPolicy]"),
        "forbidden_frontend_casts": _semantic(
            "Annotated[list[ForbiddenFrontendTypeRelation], Field(default_factory=list)]"
        ),
        "forbidden_frontend_comparisons": _semantic(
            "Annotated[list[ForbiddenFrontendTypeRelation], Field(default_factory=list)]"
        ),
        "allowed_categories": _semantic("list[SemanticExemptionCategory]"),
        "backend_allowed_contexts": _semantic("list[BackendAllowedContext]"),
        "backend_structured_contexts": _semantic("list[BackendStructuredContext]"),
        "exemption_reasons": _semantic("ExemptionReasonPolicy"),
        "frontend_exemption_budget": _semantic("FrontendExemptionBudget"),
    },
}

REQUIRED_SCENARIO_MODEL_CLASS = "RequiredAuditScenario"

REQUIRED_SCENARIO_EXPECTED_FIELDS: dict[str, dict[str, FieldExpectation]] = {
    REQUIRED_SCENARIO_MODEL_CLASS: {
        "id": _semantic("RequiredScenarioIdField"),
        "expected_sources": _semantic("tuple[RequiredScenarioSource, ...]"),
        "case_kind": _semantic("RequiredScenarioCaseKind"),
        "declaration_origin": _semantic("RequiredScenarioDeclarationOrigin"),
        "syntax": _semantic("RequiredScenarioSyntax"),
        "target_graph": _semantic("RequiredScenarioTargetGraph"),
        "expectation_kind": _semantic("RequiredScenarioExpectationKind"),
        "classification": _semantic("RequiredScenarioClassification"),
        "reason_or_origin": _semantic("RequiredScenarioReasonOrOrigin"),
        "contract_destination": _semantic("RequiredScenarioContractDestination"),
        "contract_boundary": _semantic("RequiredScenarioContractBoundary"),
        "contract_payload_source": _semantic("RequiredScenarioPayloadSource"),
        "required_candidate_fields": _semantic("tuple[RequiredScenarioCandidateFieldKey, ...]"),
        "expected_extractor_source": _semantic("RequiredScenarioExtractorSource"),
        "expected_decision_reason": _semantic("RequiredScenarioDecisionReason"),
    },
}


def _class_fields(tree: ast.Module) -> dict[str, dict[str, ast.AST]]:
    """Map class name -> {field name: annotation node} for top-level classes."""
    result: dict[str, dict[str, ast.AST]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        fields: dict[str, ast.AST] = {}
        for stmt in node.body:
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                fields[stmt.target.id] = stmt.annotation
        result[node.name] = fields
    return result


def _check_expected_fields(
    path: Path,
    expected: dict[str, dict[str, FieldExpectation]],
    *,
    reject_unexpected_fields: bool = False,
) -> list[str]:
    issues: list[str] = []
    for class_name, fields in expected.items():
        for field_name, expectation in fields.items():
            if expectation.primitive_reason is not None and not expectation.primitive_reason.strip():
                issues.append(
                    f"{class_name}.{field_name}: primitive allowance must include a reason "
                    "owned by the scripts semantic contract guard"
                )
    if not path.exists():
        return [f"{path}: file not found"]
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    actual_by_class = _class_fields(tree)
    for class_name, fields in expected.items():
        actual_fields = actual_by_class.get(class_name)
        if actual_fields is None:
            issues.append(f"{path}: class {class_name} not found")
            continue
        for field_name, expectation in fields.items():
            actual_annotation = actual_fields.get(field_name)
            if actual_annotation is None:
                issues.append(f"{path}: {class_name}.{field_name} not found")
                continue
            actual_annotation_text = ast.unparse(actual_annotation)
            if actual_annotation_text not in expectation.allowed_annotations:
                allowed = " or ".join(sorted(expectation.allowed_annotations))
                issues.append(
                    f"{path}: {class_name}.{field_name} has annotation "
                    f"'{actual_annotation_text}', expected {allowed} (contract-critical field must "
                    f"not regress to a plain primitive annotation)"
                )
        if reject_unexpected_fields:
            unexpected_fields = sorted(set(actual_fields) - set(fields))
            for field_name in unexpected_fields:
                issues.append(
                    f"{path}: {class_name}.{field_name} is not covered by the scripts semantic contract guard; "
                    "add an explicit semantic annotation expectation or a reasoned primitive allowance"
                )
    return issues


def run_check(
    semantic_types_models_path: Path = DEFAULT_SEMANTIC_TYPES_MODELS_PATH,
    required_scenario_models_path: Path = DEFAULT_REQUIRED_SCENARIO_MODELS_PATH,
) -> list[str]:
    return [
        *_check_expected_fields(
            semantic_types_models_path,
            SEMANTIC_TYPES_EXPECTED_FIELDS,
            reject_unexpected_fields=True,
        ),
        *_check_expected_fields(
            required_scenario_models_path,
            REQUIRED_SCENARIO_EXPECTED_FIELDS,
            reject_unexpected_fields=True,
        ),
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--semantic-types-models-path", type=Path, default=DEFAULT_SEMANTIC_TYPES_MODELS_PATH)
    parser.add_argument("--required-scenario-models-path", type=Path, default=DEFAULT_REQUIRED_SCENARIO_MODELS_PATH)
    args = parser.parse_args()
    issues = run_check(args.semantic_types_models_path, args.required_scenario_models_path)
    for issue in issues:
        rich_console.print_plain(issue)
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main())
