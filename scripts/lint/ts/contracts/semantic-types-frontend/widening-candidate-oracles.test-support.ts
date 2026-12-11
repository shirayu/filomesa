import { expect } from "vitest";
import type { DestinationEvidence, TrustedCandidateEvidence, TrustedTargetOrigin } from "./widening";

export interface ObjectCandidateEvidenceExpectation {
  readonly owner: TrustedTargetOrigin;
  readonly leaf: TrustedTargetOrigin;
}

export const OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS = {
  "direct-object-property": { owner: "direct", leaf: "direct" },
  "same-file-alias-object-property": { owner: "direct", leaf: "non_generic_alias" },
  "imported-alias-object-property": { owner: "direct", leaf: "non_generic_alias" },
  "object-shorthand-property": { owner: "direct", leaf: "direct" },
} as const satisfies Readonly<Record<string, ObjectCandidateEvidenceExpectation>>;

const isObjectCandidateScenarioId = (
  scenarioId: string,
): scenarioId is keyof typeof OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS =>
  Object.hasOwn(OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS, scenarioId);

export const objectCandidateEvidenceExpectation = (
  scenarioId: string,
): ObjectCandidateEvidenceExpectation | undefined =>
  isObjectCandidateScenarioId(scenarioId) ? OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS[scenarioId] : undefined;

export const assertObjectCandidateEvidenceField = (
  field: "owner" | "leaf",
  candidateEvidence: TrustedCandidateEvidence | undefined,
  evidence: DestinationEvidence,
  expectation: ObjectCandidateEvidenceExpectation | undefined,
): void => {
  if (evidence.source !== "object_property" || !expectation) {
    throw new Error(`missing independent object candidate evidence expectation for ${evidence.source}`);
  }
  const actual = candidateEvidence?.[field];
  const handoff = field === "owner" ? evidence.ownerEvidence : evidence.leafEvidence;
  expect(actual?.origin).toBe(expectation[field]);
  expect(actual?.typeNode).toBe(handoff?.typeNode);
  expect(actual?.declaration).toBe(handoff?.declaration);
};
