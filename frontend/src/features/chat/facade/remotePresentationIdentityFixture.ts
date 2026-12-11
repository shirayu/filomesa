import {
  parseMessageId,
  parseSessionId,
  parseSessionRevision,
  parseSettlementGeneration,
} from "@/types/semantic-types.gen";
import type {
  RemotePresentationIdentityCandidate,
  RemotePresentationIdentityOutcome,
} from "./remotePresentationContract";

export interface RemotePresentationIdentityFixtureCase {
  readonly caseSlug: string;
  readonly candidate: RemotePresentationIdentityCandidate;
  readonly expected: RemotePresentationIdentityCandidate;
  readonly outcome: RemotePresentationIdentityOutcome;
  readonly titleOnlyEquivalent: boolean;
}

const session = parseSessionId("00000000-0000-4000-8000-000000000001");
const selectedMessage = parseMessageId("00000000-0000-4000-8000-000000000007");
const otherSelectedMessage = parseMessageId("00000000-0000-4000-8000-000000000008");

/**
 * Independent literal oracle for accepted presentation identity. The expected
 * outcomes are intentionally not derived from the production comparator.
 */
export const REMOTE_PRESENTATION_IDENTITY_FIXTURE: readonly RemotePresentationIdentityFixtureCase[] = [
  {
    caseSlug: "present.present",
    candidate: {
      session,
      revision: parseSessionRevision(7),
      settlementGeneration: parseSettlementGeneration(3),
      selection: { kind: "selected-leaf", message_id: selectedMessage },
    },
    expected: {
      session,
      revision: parseSessionRevision(7),
      settlementGeneration: parseSettlementGeneration(3),
      selection: { kind: "selected-leaf", message_id: selectedMessage },
    },
    outcome: "accepted",
    titleOnlyEquivalent: true,
  },
  {
    caseSlug: "missing.missing",
    candidate: { session, revision: parseSessionRevision(7), selection: { kind: "empty" } },
    expected: { session, revision: parseSessionRevision(7), selection: { kind: "empty" } },
    outcome: "missing-settlement-generation",
    titleOnlyEquivalent: false,
  },
  {
    caseSlug: "present.mismatch",
    candidate: {
      session,
      revision: parseSessionRevision(7),
      settlementGeneration: parseSettlementGeneration(3),
      selection: { kind: "selected-leaf", message_id: otherSelectedMessage },
    },
    expected: {
      session,
      revision: parseSessionRevision(7),
      settlementGeneration: parseSettlementGeneration(3),
      selection: { kind: "selected-leaf", message_id: selectedMessage },
    },
    outcome: "contract-conflict",
    titleOnlyEquivalent: false,
  },
  {
    caseSlug: "older",
    candidate: {
      session,
      revision: parseSessionRevision(7),
      settlementGeneration: parseSettlementGeneration(2),
      selection: { kind: "selected-leaf", message_id: selectedMessage },
    },
    expected: {
      session,
      revision: parseSessionRevision(7),
      settlementGeneration: parseSettlementGeneration(3),
      selection: { kind: "selected-leaf", message_id: selectedMessage },
    },
    outcome: "older",
    titleOnlyEquivalent: false,
  },
  {
    caseSlug: "newer",
    candidate: {
      session,
      revision: parseSessionRevision(7),
      settlementGeneration: parseSettlementGeneration(4),
      selection: { kind: "selected-leaf", message_id: selectedMessage },
    },
    expected: {
      session,
      revision: parseSessionRevision(7),
      settlementGeneration: parseSettlementGeneration(3),
      selection: { kind: "selected-leaf", message_id: selectedMessage },
    },
    outcome: "newer",
    titleOnlyEquivalent: false,
  },
];
