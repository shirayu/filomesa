import type { ContextualTargetSource, TrustedTargetOrigin } from "../semantic-types-frontend/widening";
import type { BoundaryMetadataUnavailableReason, TargetRejectionReason } from "./contracts.gen";

declare const resolverInventoryRowIdBrand: unique symbol;
export type ResolverInventoryRowId = string & {
  readonly [resolverInventoryRowIdBrand]: "ResolverInventoryRowId";
};

export type ResolverSyntaxKind =
  | "variable_initializer"
  | "assignment_rhs"
  | "return_statement"
  | "arrow_expression_body"
  | "call_argument"
  | "spread_to_rest_argument"
  | "callback_return"
  | "object_property"
  | "object_shorthand_property"
  | "nested_object_property"
  | "dynamic_computed_key"
  | "jsx_self_closing_prop"
  | "jsx_opening_prop"
  | "jsx_namespace_or_member_prop"
  | "type_parameter"
  | "overload"
  | "rest_parameter";

export type ResolverTargetGraphKind =
  | "direct_primitive"
  | "literal_union"
  | "non_generic_alias"
  | "generic_alias"
  | "wrapped_generic_alias"
  | "conditional"
  | "wrapped_conditional"
  | "mapped"
  | "indexed_access"
  | "utility"
  | "component_props"
  | "generic_owner_object"
  | "conditional_owner_object"
  | "generic_array"
  | "readonly_generic_array"
  | "direct_concrete_array"
  | "direct_concrete_tuple"
  | "generic_callback_return"
  | "inference_derived_callback"
  | "type_parameter"
  | "constraint_derived"
  | "unresolved"
  | "unsupported";

export const CANDIDATE_FIELD_KEYS = [
  "expression",
  "label",
  "target.source",
  "target.type",
  "target.typeNode",
  "target.declaration",
  "origin",
  "evidence.owner",
  "evidence.leaf",
  "boundaryMetadata.exact",
  "boundaryMetadata.unavailable",
  "boundaryMetadata.metadata.parameterDeclaration",
  "boundaryMetadata.metadata.propertyDeclaration",
  "boundaryMetadata.metadata.propDeclaration",
  "boundaryMetadata.metadata.componentDeclaration",
] as const;

export type CandidateFieldKey = (typeof CANDIDATE_FIELD_KEYS)[number];

export type ResolverInventoryScenarioSource =
  | "required_acceptance"
  | "review_finding"
  | "schema_contract"
  | "reference_findings";

export type ResolverScenarioKind =
  | "direct_variable_initializer"
  | "direct_assignment_rhs"
  | "direct_return_statement"
  | "direct_arrow_body"
  | "direct_call_argument"
  | "resolved_overload"
  | "optional_parameter"
  | "object_property"
  | "jsx_prop"
  | "callback_return"
  | "imported_non_generic_alias_variable"
  | "imported_non_generic_alias_object_property"
  | "imported_non_generic_alias_jsx_props"
  | "future_alias_graph"
  | "recursive_alias_guard"
  | "metadata_unavailable_boundary"
  | "unsupported_target"
  | "out_of_scope_policy";

export type ResolverDeclarationOrigin = "same_file" | "imported" | "not_applicable";

export interface ResolverInventoryScenario {
  readonly id: ResolverInventoryRowId;
  readonly sources: readonly ResolverInventoryScenarioSource[];
  readonly caseKind: ResolverScenarioKind;
  readonly declarationOrigin: ResolverDeclarationOrigin;
  readonly syntax: ResolverSyntaxKind;
  readonly targetGraph: ResolverTargetGraphKind;
  readonly note?: string;
}

export type SupportedCandidateContract =
  | {
      readonly destination: "call_argument";
      readonly boundary: "exact_call_parameter";
      readonly requiredCandidateFields: readonly CandidateFieldKey[];
      readonly payloadSource: "target_declaration";
    }
  | {
      readonly destination: "object_property";
      readonly boundary: "exact_object_property";
      readonly requiredCandidateFields: readonly CandidateFieldKey[];
      readonly payloadSource: "owner_leaf_evidence";
    }
  | {
      readonly destination: "jsx_prop";
      readonly boundary: "exact_jsx_prop";
      readonly requiredCandidateFields: readonly CandidateFieldKey[];
      readonly payloadSource: "target_declaration";
    }
  | {
      readonly destination:
        | "variable_initializer"
        | "assignment_rhs"
        | "return_statement"
        | "arrow_expression_body"
        | "callback_return";
      readonly boundary: "none";
      readonly requiredCandidateFields: readonly CandidateFieldKey[];
      readonly payloadSource: "target_type" | "target_type_node" | "target_declaration";
    };

export interface MetadataUnavailableCandidateContract {
  readonly destination: ContextualTargetSource;
  readonly boundary: "unavailable";
  readonly requiredCandidateFields: readonly CandidateFieldKey[];
  readonly payloadSource: "target_type" | "target_declaration" | "owner_leaf_evidence";
}

export type ExactBoundaryShape = Exclude<SupportedCandidateContract["boundary"], "none">;
export type NoBoundaryDestination = Extract<SupportedCandidateContract, { readonly boundary: "none" }>["destination"];
export type ResolverOutOfScopeReason = "primitive_type_exempt_non_interference" | "ccw_boundary_exempt_tag";

export type ResolverInventoryExpectation =
  | {
      readonly kind: "supported_candidate";
      readonly classification: "supported_positive";
      readonly origin: TrustedTargetOrigin;
      readonly candidateContract: SupportedCandidateContract;
    }
  | {
      readonly kind: "metadata_unavailable";
      readonly classification: "metadata_unavailable";
      readonly origin: TrustedTargetOrigin;
      readonly unavailableReason: BoundaryMetadataUnavailableReason;
      readonly candidateContract: MetadataUnavailableCandidateContract;
    }
  | {
      readonly kind: "rejected";
      readonly classification: "future_rejection" | "unsupported_rejection";
      readonly reason: TargetRejectionReason;
    }
  | {
      readonly kind: "out_of_scope";
      readonly classification: "out_of_widening_resolver_scope";
      readonly reason: ResolverOutOfScopeReason;
    };

export interface ResolverStageExpectations {
  readonly extractor: ExtractorExpectation;
  readonly classifier: ClassifierExpectation;
  readonly metadata: MetadataExpectation;
  readonly candidateIntegration: CandidateIntegrationExpectation;
  readonly facts: FactsExpectation;
  readonly decision: DecisionExpectation;
}

export type ExtractorExpectation =
  | { readonly kind: "evidence_expected"; readonly source: ContextualTargetSource }
  | {
      readonly kind: "no_evidence_expected";
      readonly reason: "out_of_scope" | "unsupported_syntax" | "non_destination";
    };

export type ClassifierExpectation =
  | { readonly kind: "trusted_origin"; readonly origin: TrustedTargetOrigin }
  | { readonly kind: "rejected"; readonly reason: TargetRejectionReason }
  | { readonly kind: "not_applicable"; readonly reason: "no_evidence" | "out_of_scope" };

export type MetadataExpectation =
  | { readonly kind: "exact"; readonly boundary: ExactBoundaryShape }
  | { readonly kind: "unavailable"; readonly reason: BoundaryMetadataUnavailableReason }
  | { readonly kind: "not_applicable"; readonly reason: "rejected" | "no_boundary" | "out_of_scope" };

export type CandidateIntegrationExpectation =
  | { readonly kind: "complete_candidate"; readonly candidateContract: SupportedCandidateContract }
  | {
      readonly kind: "metadata_unavailable_candidate";
      readonly candidateContract: MetadataUnavailableCandidateContract;
    }
  | { readonly kind: "no_candidate"; readonly reason: TargetRejectionReason | "out_of_scope" | "no_evidence" };

export type FactsExpectation =
  | {
      readonly kind: "facts_expected";
      readonly sourceContract: "closed_contract" | "semantic_brand";
      readonly target: "primitive";
    }
  | {
      readonly kind: "no_facts_expected";
      readonly reason: "no_candidate" | "already_contains_source" | "out_of_scope";
    };

export type DecisionExpectation =
  | { readonly kind: "issue_expected"; readonly code: "CCW000" }
  | {
      readonly kind: "no_issue_expected";
      readonly reason:
        | "future_or_unsupported"
        | "no_facts"
        | "already_contains_source"
        | "registered_boundary"
        | "exemption"
        | "metadata_unavailable"
        | "out_of_scope";
    };

export interface ResolverInventoryRow {
  readonly scenario: ResolverInventoryScenario;
  readonly expectation: ResolverInventoryExpectation;
  readonly stageExpectations: ResolverStageExpectations;
}
