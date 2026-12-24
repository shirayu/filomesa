import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  closeSessionMutationGate,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import {
  type RuntimeHistoryApplyContext,
  requestRuntimeHistoryApply,
  resetRuntimeHistoryApplyOwnerForTests,
} from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import {
  buildActionId,
  buildMessageId,
  buildReconciliationEpisodeGeneration,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import { DURABLE_ACTION_KIND } from "@/types/api/contracts.gen";
import type { RuntimeHistoryActionSettlement, RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import { createRemotePresentationIdentity, REMOTE_PRESENTATION_PROVENANCE } from "./remotePresentationContract";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  commitSettledHistoryForApplyOwner,
  type SessionHistoryApplyOwnerParams,
} from "./useChatPageEffects.sessionHistory.applyOwner";
import {
  buildChatHistoryResponse,
  buildMessage,
  buildSessionResponse,
  createMockPendingRemotePresentation,
  createParams,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

const sessionId = buildSessionId("session-conflict-1");

/**
 * Builds the exact `RuntimeHistoryApplyContext` the facade would have created for this settled
 * payload, so these apply-owner-level tests exercise the real identity/generation match instead of
 * a boolean-only ack.
 */
const contextForPayload = (
  payload: RuntimeHistorySettledResponse,
  episodeGeneration = buildReconciliationEpisodeGeneration(1),
): RuntimeHistoryApplyContext => ({
  reconciliationTriggerReason: "route",
  settledIdentity: createRemotePresentationIdentity(payload),
  episodeGeneration,
});

const messages = [
  buildMessage("root", null, "user", "root"),
  buildMessage("child1", "root", "assistant", "old assistant"),
  buildMessage("child2", "root", "assistant", "sibling assistant"),
];

const renderMountedApplyOwner = (overrides: Partial<EffectParams> = {}) => {
  const params = createParams({
    isLoading: false,
    sessionId,
    currentSessionId: sessionId,
    activeMessageId: buildMessageId("child1"),
    historyData: buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
      messages,
      { selection: { kind: "selected-leaf", message_id: buildMessageId("child1") } },
    ),
    isFollowingRef: { current: true },
    ...overrides,
  });
  const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
    initialProps: params,
  });
  return { params, rerender };
};

const buildApplyOwnerParams = (
  currentSessionId: ReturnType<typeof buildSessionId>,
): SessionHistoryApplyOwnerParams => ({
  sessionId: currentSessionId,
  ownerToken: Symbol("test-owner"),
  isLoading: false,
  loadChatHistory: vi.fn(),
  pendingActiveMessageIdAfterDeleteRef: { current: undefined },
  preservedActiveMessageIdRef: { current: undefined },
  lastSyncedSessionKeyRef: { current: null },
  visibleMessages: messages,
  activeMessageId: buildMessageId("child1"),
  lastAppliedSettlementGenerationRef: { current: null },
  isFollowingRef: { current: true },
  justFinishedAwaitingReconciliationRef: { current: false },
  dirtySaveBoundaryKeyRef: { current: null },
  hasMessageEditDraftRef: { current: false },
});

describe("commitSettledHistoryForApplyOwner via the registered apply owner", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    resetChatSaveCoordinatorForTest();
    resetRuntimeHistoryApplyOwnerForTests();
  });

  afterEach(() => {
    teardownDomEffectTestEnv();
  });

  it("terminal-handoffs a same-clock-selection-conflict instead of accepting or silently no-opping it", () => {
    renderMountedApplyOwner();
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);

    // Same revision and settlement generation as the mounted sync mark, but a different selected
    // leaf: a same-clock-selection-conflict, which must never be silently accepted or treated as a
    // stale non-effect.
    const conflictingPayload = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
      messages,
      { selection: { kind: "selected-leaf", message_id: buildMessageId("child2") } },
    ).runtime_history;

    const context = contextForPayload(conflictingPayload);
    const ack = requestRuntimeHistoryApply(sessionId, conflictingPayload, context);

    expect(ack).toEqual({
      accepted: false,
      rejectionReason: "contract-conflict",
      settledIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    });
  });

  it("does not reopen an already-closed mutation gate when the ack is a same-clock-selection-conflict", () => {
    renderMountedApplyOwner();
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);
    closeSessionMutationGate(sessionId);
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);

    const conflictingPayload = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
      messages,
      { selection: { kind: "selected-leaf", message_id: buildMessageId("child2") } },
    ).runtime_history;

    requestRuntimeHistoryApply(sessionId, conflictingPayload, contextForPayload(conflictingPayload));

    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("returns a plain stale rejection (no contract-conflict) when no owner is mounted for the session", () => {
    resetRuntimeHistoryApplyOwnerForTests();
    const unmountedSessionId = buildSessionId("session-conflict-unmounted");
    const payload = buildChatHistoryResponse(
      buildSessionResponse(unmountedSessionId, { revision: buildSessionRevision(1) }),
      messages,
    ).runtime_history;

    const context = contextForPayload(payload);
    const ack = requestRuntimeHistoryApply(unmountedSessionId, payload, context);

    expect(ack).toEqual({
      accepted: false,
      rejectionReason: "owner-missing",
      settledIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    });
  });

  it("rejects a payload whose own session_id does not match the mounted owner's session as a plain stale non-effect", () => {
    const { params } = renderMountedApplyOwner();
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);
    vi.mocked(params.loadChatHistory).mockClear();

    const wrongSessionPayload = buildChatHistoryResponse(
      buildSessionResponse(buildSessionId("session-conflict-2"), { revision: buildSessionRevision(1) }),
      messages,
    ).runtime_history;

    const context = contextForPayload(wrongSessionPayload);
    const ack = requestRuntimeHistoryApply(sessionId, wrongSessionPayload, context);

    expect(ack).toEqual({
      accepted: false,
      rejectionReason: "stale",
      settledIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    });
    expect(params.loadChatHistory).not.toHaveBeenCalled();
  });

  it("does not call loadChatHistory for a settled payload arriving while the apply owner is streaming with a visible optimistic message", () => {
    const params = buildApplyOwnerParams(sessionId);
    params.isLoading = true;
    params.visibleMessages = messages;
    const settledPayload = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      messages,
      { selection: { kind: "selected-leaf", message_id: buildMessageId("child2") } },
    ).runtime_history;

    commitSettledHistoryForApplyOwner(sessionId, settledPayload, params, contextForPayload(settledPayload));

    expect(params.loadChatHistory).not.toHaveBeenCalled();
  });

  it("clears the just-finished guard when a local-stream recovery applies a provider-failed terminal snapshot", () => {
    const params = buildApplyOwnerParams(sessionId);
    params.justFinishedAwaitingReconciliationRef = { current: true };
    const failedAction = {
      action_id: buildActionId("failed-action"),
      action_kind: DURABLE_ACTION_KIND.SEND,
      revision: buildSessionRevision(2),
      settlement_generation: buildSettlementGeneration(2),
      selected_message_id: buildMessageId("child2"),
      terminal_result: { ok: false },
    } satisfies RuntimeHistoryActionSettlement;
    const settledPayload = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      messages,
      {
        settlement_generation: buildSettlementGeneration(2),
        selection: { kind: "selected-leaf", message_id: buildMessageId("child2") },
        action_settlement: failedAction,
      },
    ).runtime_history;

    const ack = commitSettledHistoryForApplyOwner(sessionId, settledPayload, params, {
      ...contextForPayload(settledPayload),
      reconciliationTriggerReason: "local-stream",
    });

    expect(ack).toMatchObject({ accepted: true, disposition: "applied" });
    expect(params.justFinishedAwaitingReconciliationRef?.current).toBe(false);
  });

  it("returns an accepted pending acknowledgment with the exact handed-off snapshot identity", () => {
    const params = buildApplyOwnerParams(sessionId);
    params.isLoading = true;
    params.pendingRemotePresentation = createMockPendingRemotePresentation();
    const settledPayload = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      messages,
      { selection: { kind: "selected-leaf", message_id: buildMessageId("child2") } },
    ).runtime_history;
    const context = contextForPayload(settledPayload);

    const ack = commitSettledHistoryForApplyOwner(sessionId, settledPayload, params, context);

    expect(ack).toEqual({
      accepted: true,
      disposition: "pending",
      settledIdentity: context.settledIdentity,
      pendingSnapshotIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    });
    expect(params.pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledOnce();
    expect(params.loadChatHistory).not.toHaveBeenCalled();
  });

  it("reopens a closed gate when recovery confirms the already-applied settled identity", () => {
    const params = buildApplyOwnerParams(sessionId);
    params.lastSyncedSessionKeyRef.current = {
      kind: "session",
      sessionId,
      identity: {
        session: sessionId,
        revision: buildSessionRevision(1),
        settlementGeneration: buildSettlementGeneration(1),
        selection: { kind: "selected-leaf", message_id: buildMessageId("child1") },
      },
      provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    };
    const settledPayload = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
      messages,
      {
        settlement_generation: buildSettlementGeneration(1),
        selection: { kind: "selected-leaf", message_id: buildMessageId("child1") },
      },
    ).runtime_history;

    closeSessionMutationGate(sessionId);
    const context = contextForPayload(settledPayload);
    const ack = commitSettledHistoryForApplyOwner(sessionId, settledPayload, params, context);

    expect(ack).toEqual({
      accepted: true,
      disposition: "applied",
      settledIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    });
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(params.loadChatHistory).not.toHaveBeenCalled();
  });

  it("rejects an old session callback before it can use the new session's mutable apply params", () => {
    const nextSessionId = buildSessionId("session-conflict-next");
    const params = buildApplyOwnerParams(nextSessionId);
    const payload = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      messages,
    ).runtime_history;

    const context = contextForPayload(payload);
    const ack = commitSettledHistoryForApplyOwner(sessionId, payload, params, context);

    expect(ack).toEqual({
      accepted: false,
      rejectionReason: "stale",
      settledIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    });
    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.lastSyncedSessionKeyRef.current).toBeNull();
    expect(params.lastAppliedSettlementGenerationRef?.current).toBeNull();
  });
});
