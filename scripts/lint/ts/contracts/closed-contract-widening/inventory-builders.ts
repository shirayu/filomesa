import type { ContextualTargetSource, TrustedTargetOrigin } from "../semantic-types-frontend/widening";
import type {
  BoundaryMetadataUnavailableReason,
  ResolverMatrixClassification,
  TargetRejectionReason,
} from "./contracts.gen";
import { deriveStageExpectations } from "./derive-stage-expectations";
import type {
  DecisionExpectation,
  MetadataUnavailableCandidateContract,
  NoBoundaryDestination,
  ResolverDeclarationOrigin,
  ResolverInventoryRow,
  ResolverInventoryRowId,
  ResolverInventoryScenario,
  ResolverInventoryScenarioSource,
  ResolverOutOfScopeReason,
  ResolverScenarioKind,
  ResolverSyntaxKind,
  ResolverTargetGraphKind,
  SupportedCandidateContract,
} from "./inventory-schema";

export const isResolverInventoryRowId = (value: string): value is ResolverInventoryRowId =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(value);

export const resolverInventoryRowId = (value: string): ResolverInventoryRowId => {
  if (!isResolverInventoryRowId(value)) {
    throw new Error(`invalid resolver inventory row id: ${value}`);
  }
  return value;
};

const COMMON_FIELDS = ["expression", "label", "target.source", "target.type", "origin"] as const;
const TYPE_NODE_FIELDS = [...COMMON_FIELDS, "target.typeNode"] as const;
const CALL_FIELDS = [
  ...TYPE_NODE_FIELDS,
  "target.declaration",
  "boundaryMetadata.exact",
  "boundaryMetadata.metadata.parameterDeclaration",
] as const;
const OBJECT_FIELDS = [
  ...TYPE_NODE_FIELDS,
  "evidence.owner",
  "evidence.leaf",
  "boundaryMetadata.exact",
  "boundaryMetadata.metadata.propertyDeclaration",
] as const;
const JSX_FIELDS = [
  ...TYPE_NODE_FIELDS,
  "target.declaration",
  "boundaryMetadata.exact",
  "boundaryMetadata.metadata.propDeclaration",
  "boundaryMetadata.metadata.componentDeclaration",
] as const;
const UNAVAILABLE_FIELDS = [...COMMON_FIELDS, "boundaryMetadata.unavailable"] as const;

export const noBoundaryContract = (destination: NoBoundaryDestination): SupportedCandidateContract => ({
  destination,
  boundary: "none",
  requiredCandidateFields: TYPE_NODE_FIELDS,
  payloadSource: "target_type_node",
});

export const callContract: SupportedCandidateContract = {
  destination: "call_argument",
  boundary: "exact_call_parameter",
  requiredCandidateFields: CALL_FIELDS,
  payloadSource: "target_declaration",
};

export const objectContract: SupportedCandidateContract = {
  destination: "object_property",
  boundary: "exact_object_property",
  requiredCandidateFields: OBJECT_FIELDS,
  payloadSource: "owner_leaf_evidence",
};

export const jsxContract: SupportedCandidateContract = {
  destination: "jsx_prop",
  boundary: "exact_jsx_prop",
  requiredCandidateFields: JSX_FIELDS,
  payloadSource: "target_declaration",
};

export const metadataUnavailableContract = (
  destination: ContextualTargetSource,
): MetadataUnavailableCandidateContract => ({
  destination,
  boundary: "unavailable",
  requiredCandidateFields: UNAVAILABLE_FIELDS,
  payloadSource: "target_type",
});

export const supported = (
  scenario: ResolverInventoryScenario,
  origin: TrustedTargetOrigin,
  candidateContract: SupportedCandidateContract,
): ResolverInventoryRow => {
  const expectation: ResolverInventoryRow["expectation"] = {
    kind: "supported_candidate",
    classification: "supported_positive",
    origin,
    candidateContract,
  };
  return { scenario, expectation, stageExpectations: deriveStageExpectations(scenario, expectation) };
};

export const metadataUnavailable = (
  scenario: ResolverInventoryScenario,
  reason: BoundaryMetadataUnavailableReason,
  candidateContract: MetadataUnavailableCandidateContract,
): ResolverInventoryRow => {
  const expectation: ResolverInventoryRow["expectation"] = {
    kind: "metadata_unavailable",
    classification: "metadata_unavailable",
    origin: "direct",
    unavailableReason: reason,
    candidateContract,
  };
  return { scenario, expectation, stageExpectations: deriveStageExpectations(scenario, expectation) };
};

export const rejected = (
  scenario: ResolverInventoryScenario,
  classification: Extract<ResolverMatrixClassification, "future_rejection" | "unsupported_rejection">,
  reason: TargetRejectionReason,
): ResolverInventoryRow => {
  const expectation: ResolverInventoryRow["expectation"] = { kind: "rejected", classification, reason };
  return { scenario, expectation, stageExpectations: deriveStageExpectations(scenario, expectation) };
};

export const outOfScope = (
  scenario: ResolverInventoryScenario,
  reason: ResolverOutOfScopeReason,
  decisionReason: Extract<DecisionExpectation, { readonly kind: "no_issue_expected" }>["reason"],
): ResolverInventoryRow => {
  const expectation: ResolverInventoryRow["expectation"] = {
    kind: "out_of_scope",
    classification: "out_of_widening_resolver_scope",
    reason,
  };
  const stageExpectations = deriveStageExpectations(scenario, expectation);
  if (stageExpectations.decision.kind === "no_issue_expected" && stageExpectations.decision.reason !== decisionReason) {
    throw new Error(
      `outOfScope("${scenario.id}"): decisionReason "${decisionReason}" does not match the reason "${reason}" derives ("${stageExpectations.decision.reason}")`,
    );
  }
  return { scenario, expectation, stageExpectations };
};

export const scenario = (
  id: string,
  caseKind: ResolverScenarioKind,
  syntax: ResolverSyntaxKind,
  targetGraph: ResolverTargetGraphKind,
  declarationOrigin: ResolverDeclarationOrigin = "same_file",
  sources: readonly ResolverInventoryScenarioSource[] = ["required_acceptance", "schema_contract"],
): ResolverInventoryScenario => ({
  id: resolverInventoryRowId(id),
  sources,
  caseKind,
  declarationOrigin,
  syntax,
  targetGraph,
});
