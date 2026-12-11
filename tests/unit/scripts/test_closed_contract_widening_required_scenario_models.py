import pytest
from pydantic import ValidationError

from scripts.packages.closed_contract_widening.required_scenario_models import (
    RequiredAuditScenario,
    required_scenario_id,
)
from scripts.packages.closed_contract_widening.required_scenario_vocabulary import (
    RequiredScenarioCaseKind,
    RequiredScenarioClassification,
    RequiredScenarioContractBoundary,
    RequiredScenarioContractDestination,
    RequiredScenarioDeclarationOrigin,
    RequiredScenarioExpectationKind,
    RequiredScenarioPayloadSource,
    RequiredScenarioReasonOrOrigin,
    RequiredScenarioSource,
    RequiredScenarioSyntax,
    RequiredScenarioTargetGraph,
)


def _scenario_payload() -> dict[str, object]:
    return {
        "id": required_scenario_id("direct-variable-initializer"),
        "expected_sources": (RequiredScenarioSource.REQUIRED_ACCEPTANCE,),
        "case_kind": RequiredScenarioCaseKind.DIRECT_VARIABLE_INITIALIZER,
        "declaration_origin": RequiredScenarioDeclarationOrigin.SAME_FILE,
        "syntax": RequiredScenarioSyntax.VARIABLE_INITIALIZER,
        "target_graph": RequiredScenarioTargetGraph.DIRECT_PRIMITIVE,
        "expectation_kind": RequiredScenarioExpectationKind.SUPPORTED_CANDIDATE,
        "classification": RequiredScenarioClassification.SUPPORTED_POSITIVE,
        "reason_or_origin": RequiredScenarioReasonOrOrigin.DIRECT,
        "contract_destination": RequiredScenarioContractDestination.VARIABLE_INITIALIZER,
        "contract_boundary": RequiredScenarioContractBoundary.NO_BOUNDARY,
        "contract_payload_source": RequiredScenarioPayloadSource.TARGET_TYPE_NODE,
        "required_candidate_fields": (),
    }


def test_required_scenario_rejects_empty_id() -> None:
    payload = _scenario_payload()
    payload["id"] = ""

    with pytest.raises(ValidationError):
        RequiredAuditScenario.model_validate(payload)


def test_required_scenario_rejects_unknown_source_tag() -> None:
    payload = _scenario_payload()
    payload["expected_sources"] = ("temporary-audit-log",)

    with pytest.raises(ValidationError):
        RequiredAuditScenario.model_validate(payload)


def test_required_scenario_rejects_unknown_candidate_field_key() -> None:
    payload = _scenario_payload()
    payload["required_candidate_fields"] = ("target.rawString",)

    with pytest.raises(ValidationError):
        RequiredAuditScenario.model_validate(payload)
