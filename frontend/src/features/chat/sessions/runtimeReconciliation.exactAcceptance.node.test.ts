import { beforeEach, describe, expect, it } from "vitest";
import {
  commitSettledHistoryForApplyOwner,
  type SessionHistoryApplyOwnerParams,
} from "@/features/chat/facade/useChatPageEffects.sessionHistory.applyOwner";
import {
  closeSessionMutationGate,
  commitExactAcceptedApplyRevision,
  ExactAcceptedApplyRevisionMismatchError,
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import type { RuntimeHistoryApplyContext } from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import { createAppliedAck } from "@/features/chat/sessions/runtimeReconciliationFacade.ack";
import {
  buildMessageId,
  buildReconciliationEpisodeGeneration,
  buildSessionId,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import { parseSessionRevision, type SessionId } from "@/types/semantic-types.gen";
import type { RemotePresentationIdentity } from "../facade/remotePresentationContract";

/**
 * Independently owned transition fixture for Task 01-04's exact acceptance contract (source of
 * truth: `01-04.md` "Add an independently owned transition fixture that mutates exactly one
 * identity, generation, or disposition field at a time and verifies fail-closed behavior through
 * production apply paths"). Each row starts from one baseline identity/context pair that is proven
 * to succeed, then flips exactly one field and asserts the resulting production call is rejected
 * (fail-closed) instead of silently succeeding. This is not a re-derivation of
 * `commitExactAcceptedApplyRevision`'s own comparison: the expected pass/fail outcome per row is
 * transcribed by hand below, independent of the implementation under test.
 */

const baseSessionId: SessionId = buildSessionId("00000000-0000-4000-8000-0000000e0001");
const otherSessionId: SessionId = buildSessionId("00000000-0000-4000-8000-0000000e0002");

const baseIdentity: RemotePresentationIdentity = {
  session: baseSessionId,
  revision: parseSessionRevision(5),
  settlementGeneration: buildSettlementGeneration(5),
  selection: { kind: "empty" },
};

const baseContext: RuntimeHistoryApplyContext = {
  reconciliationTriggerReason: "route",
  settledIdentity: baseIdentity,
  episodeGeneration: buildReconciliationEpisodeGeneration(5),
};

describe("commitExactAcceptedApplyRevision - single-field mutation fail-closed fixture", () => {
  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
  });

  it("commits the baseline identity when the caller's identity exactly matches the context (control row)", () => {
    closeSessionMutationGate(baseSessionId);
    commitExactAcceptedApplyRevision(createAppliedAck(baseContext), baseContext, baseIdentity);
    expect(getExpectedSessionRevision(baseSessionId)).toBe(baseIdentity.revision);
    expect(isSessionMutationGateClosed(baseSessionId)).toBe(false);
  });

  const mutationRows: Array<{
    name: string;
    mutate: () => RemotePresentationIdentity;
  }> = [
    {
      name: "session differs from context.settledIdentity.session",
      mutate: () => ({ ...baseIdentity, session: otherSessionId }),
    },
    {
      name: "revision differs from context.settledIdentity.revision",
      mutate: () => ({ ...baseIdentity, revision: parseSessionRevision(6) }),
    },
    {
      name: "settlementGeneration differs from context.settledIdentity.settlementGeneration",
      mutate: () => ({ ...baseIdentity, settlementGeneration: buildSettlementGeneration(6) }),
    },
    {
      name: "selection differs from context.settledIdentity.selection",
      mutate: () => ({
        ...baseIdentity,
        selection: {
          kind: "selected-leaf",
          message_id: buildMessageId("00000000-0000-4000-8000-0000000e0004"),
        },
      }),
    },
  ];

  it.each(mutationRows)("throws and does not commit when $name", ({ mutate }) => {
    closeSessionMutationGate(baseSessionId);
    const mutatedIdentity = mutate();

    expect(() =>
      commitExactAcceptedApplyRevision(
        { ...createAppliedAck(baseContext), settledIdentity: mutatedIdentity },
        baseContext,
        mutatedIdentity,
      ),
    ).toThrow(ExactAcceptedApplyRevisionMismatchError);
    // Fail-closed: no revision commit and the gate remains exactly as closeSessionMutationGate left it.
    expect(() => getExpectedSessionRevision(baseSessionId)).toThrow();
    expect(isSessionMutationGateClosed(baseSessionId)).toBe(true);
  });

  it("rejects an applied acknowledgment from a different episode generation before commit", () => {
    closeSessionMutationGate(baseSessionId);
    const contextWithDifferentGeneration: RuntimeHistoryApplyContext = {
      ...baseContext,
      episodeGeneration: buildReconciliationEpisodeGeneration(999),
    };
    const mutatedAck = {
      ...createAppliedAck(baseContext),
      episodeGeneration: contextWithDifferentGeneration.episodeGeneration,
    };

    expect(() => commitExactAcceptedApplyRevision(mutatedAck, baseContext, baseIdentity)).toThrow(
      ExactAcceptedApplyRevisionMismatchError,
    );
    expect(() => getExpectedSessionRevision(baseSessionId)).toThrow();
    expect(isSessionMutationGateClosed(baseSessionId)).toBe(true);
  });
});

/**
 * Same fail-closed proof, driven through the real production apply-owner call graph
 * (`commitSettledHistoryForApplyOwner`, registered via `registerRuntimeHistoryApplyOwner` in
 * production) instead of calling the port directly, so the fixture also proves the owner rejects a
 * settled payload whose own session identity does not match the context it was given.
 */
describe("commitSettledHistoryForApplyOwner - single-field mutation fail-closed fixture", () => {
  const sessionId: SessionId = buildSessionId("00000000-0000-4000-8000-0000000e0003");

  const buildOwnerParams = (): SessionHistoryApplyOwnerParams => ({
    sessionId,
    ownerToken: Symbol("fixture-owner"),
    isLoading: false,
    loadChatHistory: () => undefined,
    pendingActiveMessageIdAfterDeleteRef: { current: undefined },
    preservedActiveMessageIdRef: { current: undefined },
    lastSyncedSessionKeyRef: { current: null },
    visibleMessages: [],
    activeMessageId: null,
    lastAppliedSettlementGenerationRef: { current: null },
    isFollowingRef: { current: true },
    justFinishedAwaitingReconciliationRef: { current: false },
    dirtySaveBoundaryKeyRef: { current: null },
    hasMessageEditDraftRef: { current: false },
  });

  const buildSettledPayload = (
    overrides: Partial<RuntimeHistorySettledResponse> = {},
  ): RuntimeHistorySettledResponse => ({
    status: "settled",
    session_id: sessionId,
    revision: parseSessionRevision(1),
    settlement_generation: buildSettlementGeneration(1),
    selection: { kind: "empty" },
    messages: [],
    workflow_history: [],
    ...overrides,
  });

  const contextForPayload = (payload: RuntimeHistorySettledResponse): RuntimeHistoryApplyContext => ({
    reconciliationTriggerReason: "route",
    settledIdentity: {
      session: payload.session_id,
      revision: payload.revision,
      settlementGeneration: payload.settlement_generation,
      selection: payload.selection,
    },
    episodeGeneration: buildReconciliationEpisodeGeneration(1),
  });

  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
  });

  it("accepts the control row where the payload's own session matches the mounted owner's session", () => {
    const params = buildOwnerParams();
    const payload = buildSettledPayload();
    const ack = commitSettledHistoryForApplyOwner(sessionId, payload, params, contextForPayload(payload));
    expect(ack.accepted).toBe(true);
  });

  it("rejects when the settled payload's session_id does not match the mounted owner's session (fail-closed)", () => {
    const params = buildOwnerParams();
    const payload = buildSettledPayload({ session_id: otherSessionId });

    const ack = commitSettledHistoryForApplyOwner(sessionId, payload, params, contextForPayload(payload));

    expect(ack).toEqual({
      accepted: false,
      rejectionReason: "stale",
      settledIdentity: contextForPayload(payload).settledIdentity,
      episodeGeneration: contextForPayload(payload).episodeGeneration,
    });
  });

  it("rejects when the mounted owner params' own sessionId has moved on from the requested session (fail-closed)", () => {
    const params = buildOwnerParams();
    params.sessionId = otherSessionId;
    const payload = buildSettledPayload();

    const ack = commitSettledHistoryForApplyOwner(sessionId, payload, params, contextForPayload(payload));

    expect(ack.accepted).toBe(false);
  });
});
