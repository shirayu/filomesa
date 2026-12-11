import { describe, expect, it, vi } from "vitest";
import {
  closeSessionMutationGate,
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { CHAT_SESSION_CHANGED_MUTATION } from "@/services/crossTabEvents";
import {
  buildMessageId,
  buildPartId,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { ChatBoundaryKey, SessionId, SettlementGeneration } from "@/types/semantic-types.gen";
import { applyPendingRemotePresentation } from "./remotePresentationApply";
import { REMOTE_PRESENTATION_PROVENANCE } from "./remotePresentationContract";
import { buildChatHistoryResponse, buildMessage } from "./useChatPageEffects.testUtils";
import type { PendingRemotePresentationSnapshot } from "./useChatPendingRemotePresentation";

const sessionId: SessionId = buildSessionId("apply-session");
const boundaryKey: ChatBoundaryKey = createSessionChatBoundaryKey(sessionId);
const settlementGeneration: SettlementGeneration = buildSettlementGeneration(3);

const buildApiMessage = (
  id: string,
  parentChatMessageId: string | null,
  role: ChatMessageResponse["role"],
  content: string,
  createdAt: string,
): ChatMessageResponse => ({
  id: buildMessageId(id),
  role,
  parts: [{ id: buildPartId(`${id}-part`), type: "text", text: content }],
  session_id: sessionId,
  user_id: buildUserId("apply-user"),
  parent_chat_message_id: parentChatMessageId ? buildMessageId(parentChatMessageId) : null,
  created_at: createdAt,
});

const oldMessages = [
  buildMessage("root", null, "user", "question"),
  buildMessage("old-leaf", "root", "assistant", "old answer"),
];
const appliedMessages = [
  buildApiMessage("root", null, "user", "question", "2026-02-20T00:00:00Z"),
  buildApiMessage("old-leaf", "root", "assistant", "old answer", "2026-02-20T00:00:01Z"),
  buildApiMessage("new-leaf", "root", "assistant", "new answer", "2026-02-20T00:00:02Z"),
];

const createHistory = (
  overrides: { revision?: number; generation?: number; messages?: ChatMessageResponse[] } = {},
) => {
  const revision = buildSessionRevision(overrides.revision ?? 2);
  const generation = buildSettlementGeneration(overrides.generation ?? 3);
  return buildChatHistoryResponse({ id: sessionId, revision }, overrides.messages ?? appliedMessages, {
    settlement_generation: generation,
    selection: { kind: "selected-leaf", message_id: buildMessageId("new-leaf") },
  });
};

const createPending = (
  overrides: Partial<PendingRemotePresentationSnapshot> = {},
): PendingRemotePresentationSnapshot => ({
  sessionId,
  identity: {
    session: sessionId,
    revision: buildSessionRevision(2),
    settlementGeneration,
    selection: { kind: "selected-leaf", message_id: buildMessageId("new-leaf") },
  },
  latestLeafId: buildMessageId("new-leaf"),
  provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
  displayHint: { kind: "generic" },
  ...overrides,
});

const createParams = (overrides: Partial<Parameters<typeof applyPendingRemotePresentation>[0]> = {}) => ({
  pendingSnapshot: createPending(),
  currentSessionId: sessionId,
  historyData: createHistory(),
  activeMessageId: buildMessageId("old-leaf"),
  visibleMessages: oldMessages,
  isFollowing: false,
  isStreaming: false,
  boundaryKey,
  dirtySaveBoundaryKeyRef: { current: null },
  hasMessageEditDraftRef: { current: false },
  justFinishedAwaitingReconciliationRef: { current: false },
  lastAppliedSettlementGenerationRef: { current: null },
  lastSyncedSessionKeyRef: { current: null },
  crossTabSessionChangeHintsRef: { current: new Map() },
  loadChatHistory: vi.fn(),
  clearIfConverged: vi.fn(),
  ...overrides,
});

describe("applyPendingRemotePresentation", () => {
  it("commits tree, selected leaf, revision, gate, and clear as one accepted apply", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const params = createParams();

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "applied" });

    expect(params.loadChatHistory).toHaveBeenCalledWith(appliedMessages, buildMessageId("new-leaf"));
    expect(params.clearIfConverged).toHaveBeenCalledWith(createPending().identity);
    expect(params.lastAppliedSettlementGenerationRef.current).toBe(settlementGeneration);
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("keeps pending, tree, revision, and gate unchanged when apply fails", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const params = createParams({
      loadChatHistory: vi.fn(() => {
        throw new Error("load failed");
      }),
    });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "failed" });

    expect(params.clearIfConverged).not.toHaveBeenCalled();
    expect(params.lastAppliedSettlementGenerationRef.current).toBeNull();
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("does not apply a history response whose identity no longer matches pending", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const params = createParams({ historyData: createHistory({ revision: 3, generation: 4 }) });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "stale" });

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).not.toHaveBeenCalled();
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("keeps pending when local safety is unsafe at click time", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const params = createParams({ isStreaming: true });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "unsafe", unsafeReasonKind: "in-flight-stream" });

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).not.toHaveBeenCalled();
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("keeps pending while the local stream completion is awaiting reconciliation", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const params = createParams({ justFinishedAwaitingReconciliationRef: { current: true } });

    expect(applyPendingRemotePresentation(params)).toEqual({
      status: "unsafe",
      unsafeReasonKind: "just-finished-awaiting-reconciliation",
    });

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).not.toHaveBeenCalled();
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("returns the dirty optimistic reason without changing apply-owned surfaces", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const params = createParams({ dirtySaveBoundaryKeyRef: { current: boundaryKey } });

    expect(applyPendingRemotePresentation(params)).toEqual({
      status: "unsafe",
      unsafeReasonKind: "dirty-optimistic",
    });
    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).not.toHaveBeenCalled();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("returns the in-flight persisted mutation reason from the closed contract", async () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    const params = createParams();

    await runPersistedSessionMutation(sessionId, async () => {
      expect(applyPendingRemotePresentation(params)).toEqual({
        status: "unsafe",
        unsafeReasonKind: "in-flight-persisted-mutation",
      });
      return undefined;
    });

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).not.toHaveBeenCalled();
  });

  it("keeps every apply-owned surface unchanged until the inline edit draft is discarded", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const hasMessageEditDraftRef = { current: true };
    const params = createParams({ hasMessageEditDraftRef });

    expect(applyPendingRemotePresentation(params)).toEqual({
      status: "unsafe",
      unsafeReasonKind: "message-edit-draft",
    });
    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).not.toHaveBeenCalled();
    expect(params.lastSyncedSessionKeyRef.current).toBeNull();
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);

    hasMessageEditDraftRef.current = false;

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "applied" });
    expect(params.loadChatHistory).toHaveBeenCalledWith(appliedMessages, buildMessageId("new-leaf"));
    expect(params.clearIfConverged).toHaveBeenCalledWith(createPending().identity);
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("rejects accepted-apply provenance as a pending snapshot without side effects", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const params = createParams({
      pendingSnapshot: createPending({ provenance: REMOTE_PRESENTATION_PROVENANCE["accepted-apply"] }),
    });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "failed" });

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).not.toHaveBeenCalled();
    expect(params.lastAppliedSettlementGenerationRef.current).toBeNull();
    expect(params.lastSyncedSessionKeyRef.current).toBeNull();
    expect(params.crossTabSessionChangeHintsRef.current).toEqual(new Map());
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("accepts an exact local-proven pending identity through explicit Apply", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const params = createParams({
      pendingSnapshot: createPending({ provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"] }),
    });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "applied" });
    expect(params.loadChatHistory).toHaveBeenCalledWith(appliedMessages, buildMessageId("new-leaf"));
    expect(params.clearIfConverged).toHaveBeenCalledWith(createPending().identity);
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("applies a title-only equivalent without changing tree, branch, scroll, or indicator", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const equivalentHistory = createHistory({
      messages: [
        buildApiMessage("root", null, "user", "question", "2026-02-20T00:00:00Z"),
        buildApiMessage("old-leaf", "root", "assistant", "old answer", "2026-02-20T00:00:01Z"),
      ],
    });
    equivalentHistory.runtime_history.selection = { kind: "selected-leaf", message_id: buildMessageId("old-leaf") };
    const params = createParams({
      pendingSnapshot: createPending({
        identity: {
          ...createPending().identity,
          selection: { kind: "selected-leaf", message_id: buildMessageId("old-leaf") },
        },
        latestLeafId: buildMessageId("old-leaf"),
      }),
      historyData: equivalentHistory,
      activeMessageId: buildMessageId("old-leaf"),
      lastAppliedSettlementGenerationRef: { current: settlementGeneration },
    });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "title-only-applied" });

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).toHaveBeenCalledWith(
      expect.objectContaining({ revision: buildSessionRevision(2) }),
    );
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("loads a newer generation instead of taking the title-only shortcut", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const newerGeneration = buildSettlementGeneration(4);
    const equivalentHistory = createHistory({
      generation: 4,
      messages: [
        buildApiMessage("root", null, "user", "question", "2026-02-20T00:00:00Z"),
        buildApiMessage("old-leaf", "root", "assistant", "old answer", "2026-02-20T00:00:01Z"),
      ],
    });
    equivalentHistory.runtime_history.selection = { kind: "selected-leaf", message_id: buildMessageId("old-leaf") };
    const params = createParams({
      pendingSnapshot: createPending({
        identity: {
          ...createPending().identity,
          settlementGeneration: newerGeneration,
          selection: { kind: "selected-leaf", message_id: buildMessageId("old-leaf") },
        },
        latestLeafId: buildMessageId("old-leaf"),
      }),
      historyData: equivalentHistory,
      activeMessageId: buildMessageId("old-leaf"),
      lastAppliedSettlementGenerationRef: { current: settlementGeneration },
    });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "applied" });

    expect(params.loadChatHistory).toHaveBeenCalledWith(
      equivalentHistory.runtime_history.messages,
      buildMessageId("old-leaf"),
    );
    expect(params.clearIfConverged).toHaveBeenCalledWith(
      expect.objectContaining({ revision: buildSessionRevision(2) }),
    );
    expect(params.lastAppliedSettlementGenerationRef.current).toBe(newerGeneration);
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("loads title-only-shaped history when the visible generation is unproven", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const equivalentHistory = createHistory({
      messages: [
        buildApiMessage("root", null, "user", "question", "2026-02-20T00:00:00Z"),
        buildApiMessage("old-leaf", "root", "assistant", "old answer", "2026-02-20T00:00:01Z"),
      ],
    });
    equivalentHistory.runtime_history.selection = { kind: "selected-leaf", message_id: buildMessageId("old-leaf") };
    const params = createParams({
      pendingSnapshot: createPending({
        identity: {
          ...createPending().identity,
          selection: { kind: "selected-leaf", message_id: buildMessageId("old-leaf") },
        },
        latestLeafId: buildMessageId("old-leaf"),
      }),
      historyData: equivalentHistory,
      activeMessageId: buildMessageId("old-leaf"),
    });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "applied" });

    expect(params.loadChatHistory).toHaveBeenCalledWith(
      equivalentHistory.runtime_history.messages,
      buildMessageId("old-leaf"),
    );
    expect(params.clearIfConverged).toHaveBeenCalledWith(
      expect.objectContaining({ revision: buildSessionRevision(2) }),
    );
    expect(params.lastAppliedSettlementGenerationRef.current).toBe(settlementGeneration);
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("rejects a missing settlement generation without changing any owned surface", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const historyData = createHistory();
    const invalidRuntimeHistory = { ...historyData.runtime_history };
    Reflect.deleteProperty(invalidRuntimeHistory, "settlement_generation");
    const params = createParams({
      historyData: { ...historyData, runtime_history: invalidRuntimeHistory },
    });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "stale" });
    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).not.toHaveBeenCalled();
    expect(params.lastAppliedSettlementGenerationRef.current).toBeNull();
    expect(params.lastSyncedSessionKeyRef.current).toBeNull();
    expect(params.crossTabSessionChangeHintsRef.current).toEqual(new Map());
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("consumes the caller-owned cross-tab hint only after accepted apply", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const crossTabSessionChangeHintsRef = {
      current: new Map([[sessionId, CHAT_SESSION_CHANGED_MUTATION.SAVED]]),
    };
    const params = createParams({ crossTabSessionChangeHintsRef });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "applied" });
    expect(crossTabSessionChangeHintsRef.current.has(sessionId)).toBe(false);
  });

  it.each([2, 4])("rejects a %s generation without accepted side effects", (generation) => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const params = createParams({ historyData: createHistory({ generation }) });

    expect(applyPendingRemotePresentation(params)).toEqual({ status: "stale" });
    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(params.clearIfConverged).not.toHaveBeenCalled();
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });
});
