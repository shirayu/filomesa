"""Model for the closed contract widening required audit scenario oracle.

See `required_scenario_vocabulary.py` for the independent vocabulary this model uses.
"""

from __future__ import annotations

from typing import Annotated, NewType

from pydantic import BaseModel, ConfigDict, Field

from scripts.packages.closed_contract_widening.required_scenario_vocabulary import (
    NO_BOUNDARY_CANDIDATE_FIELDS,
    UNAVAILABLE_CANDIDATE_FIELDS,
    RequiredScenarioCandidateFieldKey,
    RequiredScenarioCaseKind,
    RequiredScenarioClassification,
    RequiredScenarioContractBoundary,
    RequiredScenarioContractDestination,
    RequiredScenarioDecisionReason,
    RequiredScenarioDeclarationOrigin,
    RequiredScenarioExpectationKind,
    RequiredScenarioExtractorSource,
    RequiredScenarioPayloadSource,
    RequiredScenarioReasonOrOrigin,
    RequiredScenarioSource,
    RequiredScenarioSyntax,
    RequiredScenarioTargetGraph,
)

DEFAULT_AUDIT_SCENARIO_SOURCES = (
    RequiredScenarioSource.REQUIRED_ACCEPTANCE,
    RequiredScenarioSource.SCHEMA_CONTRACT,
)

RequiredScenarioId = NewType("RequiredScenarioId", str)
RequiredScenarioIdField = Annotated[RequiredScenarioId, Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9-]*$")]


def required_scenario_id(value: str) -> RequiredScenarioId:
    """Mark a stable required-scenario id at the source-of-truth boundary."""
    return RequiredScenarioId(value)


class RequiredAuditScenario(BaseModel):
    """One entry of the independent required audit scenario oracle.

    Transcribed by hand from the stable acceptance contract; never derived from the actual
    inventory's row builders or shared candidate contract constants.

    This intentionally covers `scenario` + `expectation` (+ its candidate contract)
    only, not all of `stageExpectations`. `stageExpectations` is not independent data
    on the TS actual-inventory side: `check-closed-contract-widening-inventory.ts`
    verifies every actual row's `stageExpectations` equals
    `deriveStageExpectations(scenario, expectation)`. Copying every
    `stageExpectations` field here would only re-describe that same derivation in a
    second place and reliably falls out of sync as `ResolverStageExpectations` grows
    fields; prior review attempts tried exactly that and reverted it.

    However, `deriveStageExpectations()` being the source of truth for
    `stageExpectations` does not make its own mapping logic correct - a check that
    only recomputes `deriveStageExpectations()` and compares the result to itself is
    an invariant check, not independent validation. This model therefore freezes the two non-trivial branches of
    `deriveStageExpectations()` as independent expected values:
    `expected_extractor_source` (the `syntax -> extractor source` mapping used by
    `rejected` scenarios) and `expected_decision_reason` (the
    `out-of-scope reason -> decision reason` mapping used by `out_of_scope`
    scenarios). Every other `stageExpectations` field is either a constant for its
    expectation kind (for example every `rejected` scenario's decision reason is
    `future_or_unsupported`) or already pinned by a field this model freezes
    directly (for example `supported_candidate` / `metadata_unavailable` extractor
    source always equals `candidateContract.destination`, which
    `contract_destination` already covers), so it does not need its own independent
    field here.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: RequiredScenarioIdField
    expected_sources: tuple[RequiredScenarioSource, ...] = DEFAULT_AUDIT_SCENARIO_SOURCES
    case_kind: RequiredScenarioCaseKind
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
    expected_extractor_source: RequiredScenarioExtractorSource = RequiredScenarioExtractorSource.NONE
    expected_decision_reason: RequiredScenarioDecisionReason = RequiredScenarioDecisionReason.NONE

    def to_payload(self) -> dict[str, str | list[str]]:
        return {
            "id": str(self.id),
            "expectedSources": [source.value for source in self.expected_sources],
            "caseKind": self.case_kind.value,
            "declarationOrigin": self.declaration_origin.value,
            "syntax": self.syntax.value,
            "targetGraph": self.target_graph.value,
            "expectationKind": self.expectation_kind.value,
            "classification": self.classification.value,
            "reasonOrOrigin": self.reason_or_origin.value,
            "contractDestination": self.contract_destination.value,
            "contractBoundary": self.contract_boundary.value,
            "contractPayloadSource": self.contract_payload_source.value,
            "requiredCandidateFields": [field.value for field in self.required_candidate_fields],
            "expectedExtractorSource": self.expected_extractor_source.value,
            "expectedDecisionReason": self.expected_decision_reason.value,
        }

    @classmethod
    def supported_no_boundary(
        cls,
        *,
        id: RequiredScenarioId,  # noqa: A002
        case_kind: RequiredScenarioCaseKind,
        declaration_origin: RequiredScenarioDeclarationOrigin,
        syntax: RequiredScenarioSyntax,
        target_graph: RequiredScenarioTargetGraph,
        reason_or_origin: RequiredScenarioReasonOrOrigin,
        contract_destination: RequiredScenarioContractDestination,
        contract_payload_source: RequiredScenarioPayloadSource,
        expected_sources: tuple[RequiredScenarioSource, ...] = DEFAULT_AUDIT_SCENARIO_SOURCES,
    ) -> RequiredAuditScenario:
        """Build a supported-candidate row with no boundary (`contract_boundary=none`)."""
        return cls(
            id=id,
            expected_sources=expected_sources,
            case_kind=case_kind,
            declaration_origin=declaration_origin,
            syntax=syntax,
            target_graph=target_graph,
            expectation_kind=RequiredScenarioExpectationKind.SUPPORTED_CANDIDATE,
            classification=RequiredScenarioClassification.SUPPORTED_POSITIVE,
            reason_or_origin=reason_or_origin,
            contract_destination=contract_destination,
            contract_boundary=RequiredScenarioContractBoundary.NO_BOUNDARY,
            contract_payload_source=contract_payload_source,
            required_candidate_fields=NO_BOUNDARY_CANDIDATE_FIELDS,
        )

    @classmethod
    def supported_exact_boundary(
        cls,
        *,
        id: RequiredScenarioId,  # noqa: A002
        case_kind: RequiredScenarioCaseKind,
        declaration_origin: RequiredScenarioDeclarationOrigin,
        syntax: RequiredScenarioSyntax,
        target_graph: RequiredScenarioTargetGraph,
        reason_or_origin: RequiredScenarioReasonOrOrigin,
        contract_destination: RequiredScenarioContractDestination,
        contract_boundary: RequiredScenarioContractBoundary,
        contract_payload_source: RequiredScenarioPayloadSource,
        required_candidate_fields: tuple[RequiredScenarioCandidateFieldKey, ...],
        expected_sources: tuple[RequiredScenarioSource, ...] = DEFAULT_AUDIT_SCENARIO_SOURCES,
    ) -> RequiredAuditScenario:
        """Build a supported-candidate row with an exact boundary shape."""
        return cls(
            id=id,
            expected_sources=expected_sources,
            case_kind=case_kind,
            declaration_origin=declaration_origin,
            syntax=syntax,
            target_graph=target_graph,
            expectation_kind=RequiredScenarioExpectationKind.SUPPORTED_CANDIDATE,
            classification=RequiredScenarioClassification.SUPPORTED_POSITIVE,
            reason_or_origin=reason_or_origin,
            contract_destination=contract_destination,
            contract_boundary=contract_boundary,
            contract_payload_source=contract_payload_source,
            required_candidate_fields=required_candidate_fields,
        )

    @classmethod
    def metadata_unavailable(
        cls,
        *,
        id: RequiredScenarioId,  # noqa: A002
        case_kind: RequiredScenarioCaseKind,
        syntax: RequiredScenarioSyntax,
        target_graph: RequiredScenarioTargetGraph,
        unavailable_reason: RequiredScenarioReasonOrOrigin,
        contract_destination: RequiredScenarioContractDestination,
        expected_sources: tuple[RequiredScenarioSource, ...] = DEFAULT_AUDIT_SCENARIO_SOURCES,
    ) -> RequiredAuditScenario:
        """Build a metadata-unavailable row (always `direct` origin, `unavailable` boundary)."""
        return cls(
            id=id,
            expected_sources=expected_sources,
            case_kind=case_kind,
            declaration_origin=RequiredScenarioDeclarationOrigin.SAME_FILE,
            syntax=syntax,
            target_graph=target_graph,
            expectation_kind=RequiredScenarioExpectationKind.METADATA_UNAVAILABLE,
            classification=RequiredScenarioClassification.METADATA_UNAVAILABLE,
            reason_or_origin=unavailable_reason,
            contract_destination=contract_destination,
            contract_boundary=RequiredScenarioContractBoundary.UNAVAILABLE,
            contract_payload_source=RequiredScenarioPayloadSource.TARGET_TYPE,
            required_candidate_fields=UNAVAILABLE_CANDIDATE_FIELDS,
        )

    @classmethod
    def rejected(
        cls,
        *,
        id: RequiredScenarioId,  # noqa: A002
        case_kind: RequiredScenarioCaseKind,
        declaration_origin: RequiredScenarioDeclarationOrigin,
        syntax: RequiredScenarioSyntax,
        target_graph: RequiredScenarioTargetGraph,
        classification: RequiredScenarioClassification,
        reason_or_origin: RequiredScenarioReasonOrOrigin,
        expected_extractor_source: RequiredScenarioExtractorSource,
        expected_sources: tuple[RequiredScenarioSource, ...] = DEFAULT_AUDIT_SCENARIO_SOURCES,
    ) -> RequiredAuditScenario:
        """Build a rejected row (future_rejection / unsupported_rejection, no candidate contract).

        `expected_extractor_source` is transcribed by hand per call site from the
        required scenario syntax, independently of
        `sourceForSyntax()` (closed-contract-widening/derive-stage-expectations.ts).
        Every rejected scenario's decision reason is the constant
        `future_or_unsupported`, so it needs no independent field.
        """
        return cls(
            id=id,
            expected_sources=expected_sources,
            case_kind=case_kind,
            declaration_origin=declaration_origin,
            syntax=syntax,
            target_graph=target_graph,
            expectation_kind=RequiredScenarioExpectationKind.REJECTED,
            classification=classification,
            reason_or_origin=reason_or_origin,
            contract_destination=RequiredScenarioContractDestination.NONE,
            contract_boundary=RequiredScenarioContractBoundary.NONE_VALUE,
            contract_payload_source=RequiredScenarioPayloadSource.NONE,
            required_candidate_fields=(),
            expected_extractor_source=expected_extractor_source,
            expected_decision_reason=RequiredScenarioDecisionReason.FUTURE_OR_UNSUPPORTED,
        )

    @classmethod
    def out_of_scope(
        cls,
        *,
        id: RequiredScenarioId,  # noqa: A002
        case_kind: RequiredScenarioCaseKind,
        syntax: RequiredScenarioSyntax,
        target_graph: RequiredScenarioTargetGraph,
        reason_or_origin: RequiredScenarioReasonOrOrigin,
        expected_decision_reason: RequiredScenarioDecisionReason,
        expected_sources: tuple[RequiredScenarioSource, ...],
    ) -> RequiredAuditScenario:
        """Build an out-of-scope row.

        `expected_decision_reason` is transcribed by hand per call site from the
        out-of-scope policy tags, independently of
        `decisionReasonForOutOfScope()`
        (closed-contract-widening/derive-stage-expectations.ts). Every out-of-scope
        scenario's extractor expectation is the constant `no_evidence_expected` /
        `out_of_scope`, so it needs no independent extractor-source field.
        """
        return cls(
            id=id,
            expected_sources=expected_sources,
            case_kind=case_kind,
            declaration_origin=RequiredScenarioDeclarationOrigin.NOT_APPLICABLE,
            syntax=syntax,
            target_graph=target_graph,
            expectation_kind=RequiredScenarioExpectationKind.OUT_OF_SCOPE,
            classification=RequiredScenarioClassification.OUT_OF_WIDENING_RESOLVER_SCOPE,
            reason_or_origin=reason_or_origin,
            contract_destination=RequiredScenarioContractDestination.NONE,
            contract_boundary=RequiredScenarioContractBoundary.NONE_VALUE,
            contract_payload_source=RequiredScenarioPayloadSource.NONE,
            required_candidate_fields=(),
            expected_decision_reason=expected_decision_reason,
        )
