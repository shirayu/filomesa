from __future__ import annotations

from pathlib import Path
from textwrap import dedent

from scripts.lint.py.contracts.check_scripts_semantic_contract_types import (
    FieldExpectation,
    _check_expected_fields,
    run_check,
)


def _write(path: Path, source: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dedent(source), encoding="utf-8")
    return path


def _semantic_models_source(
    *,
    identifier_category_annotation: str = "SemanticTypeCategoryField",
    identifier_runtime_annotation: str = "RuntimeRepresentation",
    identifier_enforcement_scope_annotation: str = "list[EnforcementTarget]",
    identifier_frontend_enforcement_annotation: str = "FrontendEnforcementMode",
) -> str:
    return f"""
    class NameMatcher:
        kind: NameMatcherKind
        value: str
        require_longer_than: int

    class IdentifierPolicy:
        category: {identifier_category_annotation}
        names: list[SemanticIdentifierNameField]
        matchers: Annotated[list[NameMatcher], Field(default_factory=list)]
        python_type: PythonTypeNameField
        typescript_type: TypeScriptTypeNameField
        runtime: {identifier_runtime_annotation}
        owner: SemanticPolicyOwnerField
        parser: SemanticPolicyParserField
        boundaries: list[SemanticPolicyBoundaryField]
        generate_frontend_brand: bool
        decision_notes: list[str]
        enforcement_scope: {identifier_enforcement_scope_annotation}
        frontend_enforcement: {identifier_frontend_enforcement_annotation}

    class ForbiddenFrontendTypeRelation:
        from_type: TypeScriptTypeNameField
        to_type: TypeScriptTypeNameField
        diagnostic_code: SemanticDiagnosticCodeField
        message: FrontendRelationMessageField

    class BackendAllowedContext:
        kind: BackendAllowedContextKind
        exact: SemanticIdentifierNameField

    class BackendStructuredContext:
        kind: BackendStructuredContextKind
        names: list[SemanticIdentifierNameField]

    class ExemptionReasonPolicy:
        minimum_length: int
        forbidden_terms: list[ForbiddenExemptionTermField]

    class FrontendExemptionBudget:
        max_total: int
        by_reason: dict[ExemptionReasonField, int]

    class SemanticTypesPolicy:
        schema_version: int
        unregistered_id_matchers: Annotated[list[NameMatcher], Field(default_factory=list)]
        excluded_name_matchers: Annotated[list[NameMatcher], Field(default_factory=list)]
        diagnostic_codes: dict[SemanticDiagnosticCodeField, str]
        identifiers: list[IdentifierPolicy]
        forbidden_frontend_casts: Annotated[list[ForbiddenFrontendTypeRelation], Field(default_factory=list)]
        forbidden_frontend_comparisons: Annotated[list[ForbiddenFrontendTypeRelation], Field(default_factory=list)]
        allowed_categories: list[SemanticExemptionCategory]
        backend_allowed_contexts: list[BackendAllowedContext]
        backend_structured_contexts: list[BackendStructuredContext]
        exemption_reasons: ExemptionReasonPolicy
        frontend_exemption_budget: FrontendExemptionBudget
    """


def _required_scenario_models_source(
    *,
    id_annotation: str = "RequiredScenarioIdField",
    expected_sources_annotation: str = "tuple[RequiredScenarioSource, ...]",
    case_kind_annotation: str = "RequiredScenarioCaseKind",
) -> str:
    return f"""
    class RequiredAuditScenario:
        id: {id_annotation}
        expected_sources: {expected_sources_annotation}
        case_kind: {case_kind_annotation}
        declaration_origin: RequiredScenarioDeclarationOrigin
        syntax: RequiredScenarioSyntax
        target_graph: RequiredScenarioTargetGraph
        expectation_kind: RequiredScenarioExpectationKind
        classification: RequiredScenarioClassification
        reason_or_origin: RequiredScenarioReasonOrOrigin
        contract_destination: RequiredScenarioContractDestination
        contract_boundary: RequiredScenarioContractBoundary
        contract_payload_source: RequiredScenarioPayloadSource
        required_candidate_fields: tuple[RequiredScenarioCandidateFieldKey, ...]
        expected_extractor_source: RequiredScenarioExtractorSource
        expected_decision_reason: RequiredScenarioDecisionReason
    """


def test_required_scenario_id_plain_primitive_is_rejected(tmp_path: Path) -> None:
    """Python model fields drive the generated TS contract, so TS regression is covered here."""
    semantic_models = _write(tmp_path / "semantic_models.py", _semantic_models_source())
    required_models = _write(
        tmp_path / "required_scenario_models.py",
        _required_scenario_models_source(id_annotation="str"),
    )

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{required_models}: RequiredAuditScenario.id has annotation 'str', expected RequiredScenarioIdField "
        "(contract-critical field must not regress to a plain primitive annotation)"
    ]


def test_required_scenario_contract_fields_plain_primitive_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(tmp_path / "semantic_models.py", _semantic_models_source())
    required_models = _write(
        tmp_path / "required_scenario_models.py",
        _required_scenario_models_source(case_kind_annotation="str"),
    )

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{required_models}: RequiredAuditScenario.case_kind has annotation 'str', expected "
        "RequiredScenarioCaseKind (contract-critical field must not regress to a plain primitive annotation)"
    ]


def test_required_scenario_contract_field_union_widening_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(tmp_path / "semantic_models.py", _semantic_models_source())
    required_models = _write(
        tmp_path / "required_scenario_models.py",
        _required_scenario_models_source(case_kind_annotation="RequiredScenarioCaseKind | str"),
    )

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{required_models}: RequiredAuditScenario.case_kind has annotation 'RequiredScenarioCaseKind | str', "
        "expected RequiredScenarioCaseKind (contract-critical field must not regress to a plain "
        "primitive annotation)"
    ]


def test_required_scenario_tuple_field_plain_primitive_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(tmp_path / "semantic_models.py", _semantic_models_source())
    required_models = _write(
        tmp_path / "required_scenario_models.py",
        _required_scenario_models_source(expected_sources_annotation="tuple[str, ...]"),
    )

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{required_models}: RequiredAuditScenario.expected_sources has annotation 'tuple[str, ...]', "
        "expected tuple[RequiredScenarioSource, ...] (contract-critical field must not regress to a plain "
        "primitive annotation)"
    ]


def test_required_scenario_list_container_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(tmp_path / "semantic_models.py", _semantic_models_source())
    required_models = _write(
        tmp_path / "required_scenario_models.py",
        _required_scenario_models_source(expected_sources_annotation="list[RequiredScenarioSource]"),
    )

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{required_models}: RequiredAuditScenario.expected_sources has annotation 'list[RequiredScenarioSource]', "
        "expected tuple[RequiredScenarioSource, ...] (contract-critical field must not regress to a plain "
        "primitive annotation)"
    ]


def test_required_scenario_wrong_semantic_alias_is_rejected(tmp_path: Path) -> None:
    """A same-prefix but wrong RequiredScenario* alias must be rejected, not just non-RequiredScenario types."""
    semantic_models = _write(tmp_path / "semantic_models.py", _semantic_models_source())
    required_models = _write(
        tmp_path / "required_scenario_models.py",
        _required_scenario_models_source(case_kind_annotation="RequiredScenarioIdField"),
    )

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{required_models}: RequiredAuditScenario.case_kind has annotation 'RequiredScenarioIdField', expected "
        "RequiredScenarioCaseKind (contract-critical field must not regress to a plain primitive annotation)"
    ]


def test_required_scenario_missing_field_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(tmp_path / "semantic_models.py", _semantic_models_source())
    required_models = _write(
        tmp_path / "required_scenario_models.py",
        """
        class RequiredAuditScenario:
            id: RequiredScenarioIdField
            expected_sources: tuple[RequiredScenarioSource, ...]
            declaration_origin: RequiredScenarioDeclarationOrigin
            syntax: RequiredScenarioSyntax
            target_graph: RequiredScenarioTargetGraph
            expectation_kind: RequiredScenarioExpectationKind
            classification: RequiredScenarioClassification
            reason_or_origin: RequiredScenarioReasonOrOrigin
            contract_destination: RequiredScenarioContractDestination
            contract_boundary: RequiredScenarioContractBoundary
            contract_payload_source: RequiredScenarioPayloadSource
            required_candidate_fields: tuple[RequiredScenarioCandidateFieldKey, ...]
            expected_extractor_source: RequiredScenarioExtractorSource
            expected_decision_reason: RequiredScenarioDecisionReason
        """,
    )

    issues = run_check(semantic_models, required_models)

    assert issues == [f"{required_models}: RequiredAuditScenario.case_kind not found"]


def test_required_scenario_uncovered_field_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(tmp_path / "semantic_models.py", _semantic_models_source())
    required_source = _required_scenario_models_source().replace(
        "expected_decision_reason: RequiredScenarioDecisionReason",
        "expected_decision_reason: RequiredScenarioDecisionReason\n"
        "        new_contract_field: RequiredScenarioDecisionReason",
    )
    required_models = _write(
        tmp_path / "required_scenario_models.py",
        required_source,
    )

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{required_models}: RequiredAuditScenario.new_contract_field is not covered by the scripts semantic "
        "contract guard; add an explicit semantic annotation expectation or a reasoned primitive allowance"
    ]


def test_semantic_type_policy_plain_primitive_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(
        tmp_path / "semantic_models.py",
        _semantic_models_source(identifier_category_annotation="str"),
    )
    required_models = _write(tmp_path / "required_scenario_models.py", _required_scenario_models_source())

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{semantic_models}: IdentifierPolicy.category has annotation 'str', expected SemanticTypeCategoryField "
        "(contract-critical field must not regress to a plain primitive annotation)"
    ]


def test_semantic_type_policy_runtime_plain_primitive_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(
        tmp_path / "semantic_models.py",
        _semantic_models_source(identifier_runtime_annotation="str"),
    )
    required_models = _write(tmp_path / "required_scenario_models.py", _required_scenario_models_source())

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{semantic_models}: IdentifierPolicy.runtime has annotation 'str', expected RuntimeRepresentation "
        "(contract-critical field must not regress to a plain primitive annotation)"
    ]


def test_semantic_type_policy_enforcement_scope_plain_primitive_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(
        tmp_path / "semantic_models.py",
        _semantic_models_source(identifier_enforcement_scope_annotation="list[str]"),
    )
    required_models = _write(tmp_path / "required_scenario_models.py", _required_scenario_models_source())

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{semantic_models}: IdentifierPolicy.enforcement_scope has annotation 'list[str]', "
        "expected list[EnforcementTarget] (contract-critical field must not regress to a plain "
        "primitive annotation)"
    ]


def test_semantic_type_policy_frontend_enforcement_plain_primitive_is_rejected(tmp_path: Path) -> None:
    semantic_models = _write(
        tmp_path / "semantic_models.py",
        _semantic_models_source(identifier_frontend_enforcement_annotation="str"),
    )
    required_models = _write(tmp_path / "required_scenario_models.py", _required_scenario_models_source())

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{semantic_models}: IdentifierPolicy.frontend_enforcement has annotation 'str', "
        "expected FrontendEnforcementMode (contract-critical field must not regress to a plain "
        "primitive annotation)"
    ]


def test_semantic_type_policy_uncovered_field_is_rejected(tmp_path: Path) -> None:
    semantic_source = _semantic_models_source().replace(
        "frontend_enforcement: FrontendEnforcementMode",
        "frontend_enforcement: FrontendEnforcementMode\n        new_contract_field: str",
    )
    semantic_models = _write(tmp_path / "semantic_models.py", semantic_source)
    required_models = _write(tmp_path / "required_scenario_models.py", _required_scenario_models_source())

    issues = run_check(semantic_models, required_models)

    assert issues == [
        f"{semantic_models}: IdentifierPolicy.new_contract_field is not covered by the scripts semantic "
        "contract guard; add an explicit semantic annotation expectation or a reasoned primitive allowance"
    ]


def test_primitive_allowance_requires_reason(tmp_path: Path) -> None:
    semantic_models = _write(
        tmp_path / "semantic_models.py",
        """
        class NameMatcher:
            value: str
        """,
    )

    issues = _check_expected_fields(
        semantic_models,
        {
            "NameMatcher": {
                "value": FieldExpectation(allowed_annotations=frozenset({"str"}), primitive_reason=""),
            },
        },
    )

    assert issues == [
        "NameMatcher.value: primitive allowance must include a reason owned by the scripts semantic contract guard"
    ]


def test_semantic_contract_field_aliases_are_accepted(tmp_path: Path) -> None:
    semantic_models = _write(tmp_path / "semantic_models.py", _semantic_models_source())
    required_models = _write(tmp_path / "required_scenario_models.py", _required_scenario_models_source())

    assert run_check(semantic_models, required_models) == []
