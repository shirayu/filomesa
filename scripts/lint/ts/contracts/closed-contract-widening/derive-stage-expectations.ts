import type { ContextualTargetSource, TrustedTargetOrigin } from "../semantic-types-frontend/widening";
import type {
  ResolverInventoryExpectation,
  ResolverInventoryScenario,
  ResolverStageExpectations,
} from "./inventory-schema";

const assertNever = (value: never): never => {
  throw new Error(`unsupported resolver syntax: ${String(value)}`);
};

const sourceForSyntax = (syntax: ResolverInventoryScenario["syntax"]): ContextualTargetSource => {
  switch (syntax) {
    case "variable_initializer":
    case "type_parameter":
      return "variable_initializer";
    case "assignment_rhs":
      return "assignment_rhs";
    case "return_statement":
      return "return_statement";
    case "arrow_expression_body":
      return "arrow_expression_body";
    case "call_argument":
    case "overload":
    case "rest_parameter":
      return "call_argument";
    case "spread_to_rest_argument":
      return "spread_to_rest_argument";
    case "callback_return":
      return "callback_return";
    case "object_property":
    case "object_shorthand_property":
    case "nested_object_property":
    case "dynamic_computed_key":
      return "object_property";
    case "jsx_self_closing_prop":
    case "jsx_opening_prop":
    case "jsx_namespace_or_member_prop":
      return "jsx_prop";
    default:
      return assertNever(syntax);
  }
};

/** `out_of_scope` rows do not carry a decision reason directly; it is keyed by the
 * out-of-scope policy reason. This mirrors the `outOfScope()` builder's
 * `decisionReason` argument as a pure function of `expectation.reason`, so it stays
 * decidable from `expectation` alone. */
const decisionReasonForOutOfScope = (
  reason: Extract<ResolverInventoryExpectation, { readonly kind: "out_of_scope" }>["reason"],
): Extract<ResolverStageExpectations["decision"], { readonly kind: "no_issue_expected" }>["reason"] => {
  switch (reason) {
    case "primitive_type_exempt_non_interference":
    case "ccw_boundary_exempt_tag":
      return "no_facts";
    default:
      return assertNever(reason);
  }
};

/**
 * The single source of truth for how `stageExpectations` is derived from
 * `scenario` + `expectation`. Mirrors `inventory-builders.ts`
 * (`supported` / `metadataUnavailable` / `rejected` / `outOfScope`) exactly; those
 * builders should be thought of as callers of this function, not an independent
 * source of the stage expectation shape.
 *
 * `check-closed-contract-widening-inventory.ts` uses this in two ways:
 *
 * - `checkStageExpectationsAreDerived()` verifies every actual row's
 *   `stageExpectations` is not hand-edited away from what this function computes
 *   for its `scenario` + `expectation`. This is an invariant
 *   check: because every actual row is built through the same builders that call
 *   this function, it can never catch a bug in this function's own mapping logic -
 *   recomputing the same derivation and comparing it to itself only proves
 *   internal consistency, not correctness.
 * - The required audit scenario oracle therefore does not need to freeze most of
 *   `stageExpectations` (it is pinned transitively once the invariant above holds),
 *   but it does freeze this function's two non-trivial branches independently:
 *   `sourceForSyntax()` (via `RequiredAuditScenario.expectedExtractorSource`, for
 *   `rejected` scenarios) and `decisionReasonForOutOfScope()` (via
 *   `expectedDecisionReason`, for `out_of_scope` scenarios). Every other branch is
 *   either a constant for its expectation kind or already pinned by a `scenario` /
 *   `expectation` field the oracle freezes directly.
 */
export const deriveStageExpectations = (
  scenario: ResolverInventoryScenario,
  expectation: ResolverInventoryExpectation,
): ResolverStageExpectations => {
  if (expectation.kind === "supported_candidate") {
    const { candidateContract, origin } = expectation;
    return {
      extractor: { kind: "evidence_expected", source: candidateContract.destination },
      classifier: { kind: "trusted_origin", origin },
      metadata:
        candidateContract.boundary === "none"
          ? { kind: "not_applicable", reason: "no_boundary" }
          : { kind: "exact", boundary: candidateContract.boundary },
      candidateIntegration: { kind: "complete_candidate", candidateContract },
      facts: { kind: "facts_expected", sourceContract: "closed_contract", target: "primitive" },
      decision: { kind: "issue_expected", code: "CCW000" },
    };
  }
  if (expectation.kind === "metadata_unavailable") {
    const { candidateContract, unavailableReason } = expectation;
    const origin: TrustedTargetOrigin = "direct";
    return {
      extractor: { kind: "evidence_expected", source: candidateContract.destination },
      classifier: { kind: "trusted_origin", origin },
      metadata: { kind: "unavailable", reason: unavailableReason },
      candidateIntegration: { kind: "metadata_unavailable_candidate", candidateContract },
      facts: { kind: "facts_expected", sourceContract: "closed_contract", target: "primitive" },
      decision: { kind: "no_issue_expected", reason: "metadata_unavailable" },
    };
  }
  if (expectation.kind === "rejected") {
    const { reason } = expectation;
    return {
      extractor: { kind: "evidence_expected", source: sourceForSyntax(scenario.syntax) },
      classifier: { kind: "rejected", reason },
      metadata: { kind: "not_applicable", reason: "rejected" },
      candidateIntegration: { kind: "no_candidate", reason },
      facts: { kind: "no_facts_expected", reason: "no_candidate" },
      decision: { kind: "no_issue_expected", reason: "future_or_unsupported" },
    };
  }
  return {
    extractor: { kind: "no_evidence_expected", reason: "out_of_scope" },
    classifier: { kind: "not_applicable", reason: "out_of_scope" },
    metadata: { kind: "not_applicable", reason: "out_of_scope" },
    candidateIntegration: { kind: "no_candidate", reason: "out_of_scope" },
    facts: { kind: "no_facts_expected", reason: "out_of_scope" },
    decision: { kind: "no_issue_expected", reason: decisionReasonForOutOfScope(expectation.reason) },
  };
};
