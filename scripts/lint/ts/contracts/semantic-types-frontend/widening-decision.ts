import type { BoundaryRegistryMatch } from "./widening-boundary";
import type { WideningFactsResult } from "./widening-facts";

export type WideningDecisionNoIssueReason =
  | "no_facts"
  | "already_contains_source"
  | "registered_boundary"
  | "metadata_unavailable"
  | "exemption";

export type WideningDecisionResult =
  | { readonly kind: "issue"; readonly code: "CCW000" }
  | { readonly kind: "no_issue"; readonly reason: WideningDecisionNoIssueReason };

const noFactsDecisionReason = (
  reason: Extract<WideningFactsResult, { readonly kind: "no_facts" }>["reason"],
): WideningDecisionNoIssueReason => (reason === "already_contains_source" ? "already_contains_source" : "no_facts");

/**
 * Fixed decision order: source exists -> target is primitive widening -> target does
 * not already contain the source contract -> exact boundary is not registered ->
 * exemption suppresses only an otherwise-emitted issue -> CCW000.
 * `facts` and `boundaryMatch` already encode steps 1-4 (see `wideningFactsForCandidate()`
 * and `boundaryRegistryMatchForCandidate()`); this function only orders their results and
 * consumes the exemption as the last step before emitting CCW000.
 */
export const wideningDecisionForCandidate = (
  facts: WideningFactsResult,
  boundaryMatch: BoundaryRegistryMatch,
  isExempt: boolean,
): WideningDecisionResult => {
  if (facts.kind === "no_facts") return { kind: "no_issue", reason: noFactsDecisionReason(facts.reason) };
  if (boundaryMatch.kind === "registered_boundary") return { kind: "no_issue", reason: "registered_boundary" };
  if (boundaryMatch.reason === "metadata_unavailable") return { kind: "no_issue", reason: "metadata_unavailable" };
  if (isExempt) return { kind: "no_issue", reason: "exemption" };
  return { kind: "issue", code: "CCW000" };
};
