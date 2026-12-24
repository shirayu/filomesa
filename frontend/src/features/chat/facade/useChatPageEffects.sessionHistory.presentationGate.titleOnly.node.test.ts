import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  closeSessionMutationGate,
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import {
  registerLocalCanonicalHistorySync,
  resetLocalCanonicalHistorySyncForTest,
} from "@/features/chat/sessions/localCanonicalHistorySync";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { CHAT_SESSION_CHANGED_MUTATION, type ChatSessionChangedMutation } from "@/services/crossTabEvents";
import {
  buildMessageId,
  buildReconciliationEpisodeGeneration,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import type { ChatBoundaryKey, MessageId, SessionId, SettlementGeneration } from "@/types/semantic-types.gen";
import type { RuntimeHistoryApplyContext } from "../sessions/runtimeHistoryApplyOwner";
import {
  createRemotePresentationIdentity,
  REMOTE_PRESENTATION_PROVENANCE,
  type RemotePresentationIdentity,
} from "./remotePresentationContract";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import { applySettledHistory, sessionSyncMark } from "./useChatPageEffects.sessionHistory.presentationGate";
import { buildChatHistoryResponse, buildMessage, buildSessionResponse } from "./useChatPageEffects.testUtils";
import type { ChatPendingRemotePresentationState } from "./useChatPendingRemotePresentation";

const contextFor = (identity: RemotePresentationIdentity): RuntimeHistoryApplyContext => ({
  reconciliationTriggerReason: "event",
  settledIdentity: identity,
  episodeGeneration: buildReconciliationEpisodeGeneration(1),
});

const sessionId: SessionId = buildSessionId("title-only-session");
const boundaryKey: ChatBoundaryKey = createSessionChatBoundaryKey(sessionId);
const settlementGeneration: SettlementGeneration = buildSettlementGeneration(4);
const messages = [buildMessage("root", null, "user", "root"), buildMessage("child1", "root", "assistant", "assistant")];

const createHarness = (overrides: { isLoading?: boolean; historyMessages?: typeof messages } = {}) => {
  const pendingRemotePresentation: ChatPendingRemotePresentationState = {
    pendingSnapshot: null,
    setPendingSnapshot: vi.fn(),
    clearIfConverged: vi.fn(),
  };
  const crossTabSessionChangeHints = {
    current: new Map<SessionId, ChatSessionChangedMutation>([[sessionId, CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED]]),
  };
  const lastSyncedSessionKeyRef: { current: SessionHistorySyncMark | null } = {
    current: sessionSyncMark(
      sessionId,
      createRemotePresentationIdentity(
        buildChatHistoryResponse(buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }), messages)
          .runtime_history,
      ),
      REMOTE_PRESENTATION_PROVENANCE["local-proven"],
    ),
  };
  const lastAppliedSettlementGenerationRef: { current: SettlementGeneration | null } = {
    current: settlementGeneration,
  };
  const pendingActiveMessageIdAfterDeleteRef: { current: MessageId | null | undefined } = { current: undefined };
  const preservedActiveMessageIdRef: { current: MessageId | null | undefined } = { current: undefined };
  const justFinishedAwaitingReconciliationRef: { current: boolean } = { current: false };
  const dirtySaveBoundaryKeyRef: { current: ChatBoundaryKey | null } = { current: null };
  const historyData = {
    ...buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      overrides.historyMessages ?? messages,
    ),
    runtime_history: {
      ...buildChatHistoryResponse(
        buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
        overrides.historyMessages ?? messages,
      ).runtime_history,
      selection: { kind: "selected-leaf" as const, message_id: buildMessageId("child1") },
      settlement_generation: settlementGeneration,
    },
  };

  return {
    nextIdentity: createRemotePresentationIdentity(historyData.runtime_history),
    pendingRemotePresentation,
    crossTabSessionChangeHints,
    lastSyncedSessionKeyRef,
    lastAppliedSettlementGenerationRef,
    params: {
      sessionId,
      historyData,
      isLoading: overrides.isLoading ?? false,
      boundaryKey,
      activeMessageId: buildMessageId("child1"),
      lastSyncedSessionKeyRef,
      loadChatHistory: vi.fn(),
      pendingActiveMessageIdAfterDeleteRef,
      preservedActiveMessageIdRef,
      crossTabSessionChangeHints,
      visibleMessages: messages,
      lastAppliedSettlementGenerationRef,
      isFollowingRef: { current: false },
      justFinishedAwaitingReconciliationRef,
      pendingRemotePresentation,
      dirtySaveBoundaryKeyRef,
    },
  };
};

describe("applySettledHistory - title-only and presentation-gate precedence", () => {
  beforeEach(() => {
    resetLocalCanonicalHistorySyncForTest();
  });

  it("applies title-only equivalence without position or indicator effects when not following", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    const harness = createHarness();

    applySettledHistory(harness.nextIdentity, harness.params, contextFor(harness.nextIdentity));

    expect(harness.params.loadChatHistory).not.toHaveBeenCalled();
    expect(harness.pendingRemotePresentation.setPendingSnapshot).not.toHaveBeenCalled();
    expect(harness.crossTabSessionChangeHints.current.has(sessionId)).toBe(false);
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("applies settled equivalence when no cross-tab hint survived", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    const harness = createHarness();
    harness.crossTabSessionChangeHints.current.clear();

    applySettledHistory(harness.nextIdentity, harness.params, contextFor(harness.nextIdentity));

    expect(harness.params.loadChatHistory).not.toHaveBeenCalled();
    expect(harness.pendingRemotePresentation.setPendingSnapshot).not.toHaveBeenCalled();
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("routes a title-only hint with a graph difference to pending while not following", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    const changedMessages = [...messages, buildMessage("new-child", "child1", "assistant", "new")];
    const harness = createHarness({ historyMessages: changedMessages });

    applySettledHistory(harness.nextIdentity, harness.params, contextFor(harness.nextIdentity));

    expect(harness.params.loadChatHistory).not.toHaveBeenCalled();
    expect(harness.pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledWith(
      expect.objectContaining({ latestLeafId: buildMessageId("new-child") }),
    );
    expect(getExpectedSessionRevision(sessionId)).toBe(1);
    expect(harness.crossTabSessionChangeHints.current.has(sessionId)).toBe(true);
  });

  it("routes a newer generation to pending instead of the title-only shortcut", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const harness = createHarness();
    harness.params.historyData = {
      ...harness.params.historyData,
      runtime_history: {
        ...harness.params.historyData.runtime_history,
        settlement_generation: buildSettlementGeneration(5),
      },
    };

    harness.nextIdentity = createRemotePresentationIdentity(harness.params.historyData.runtime_history);
    applySettledHistory(harness.nextIdentity, harness.params, contextFor(harness.nextIdentity));

    expect(harness.params.loadChatHistory).not.toHaveBeenCalled();
    expect(harness.pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledWith(
      expect.objectContaining({
        identity: expect.objectContaining({ settlementGeneration: buildSettlementGeneration(5) }),
      }),
    );
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
    expect(harness.crossTabSessionChangeHints.current.has(sessionId)).toBe(true);
  });

  it("routes title-only-shaped history to pending when the visible generation is unproven", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const harness = createHarness();
    harness.lastAppliedSettlementGenerationRef.current = null;

    applySettledHistory(harness.nextIdentity, harness.params, contextFor(harness.nextIdentity));

    expect(harness.params.loadChatHistory).not.toHaveBeenCalled();
    expect(harness.pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledWith(
      expect.objectContaining({ sessionId }),
    );
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
    expect(harness.crossTabSessionChangeHints.current.has(sessionId)).toBe(true);
  });

  it("accepts a same-tab canonical save sync without replacing the visible branch", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    const changedMessages = [...messages, buildMessage("edited", "root", "user", "edited")];
    const harness = createHarness({ historyMessages: changedMessages });
    registerLocalCanonicalHistorySync(sessionId, harness.params.historyData.runtime_history);

    applySettledHistory(harness.nextIdentity, harness.params, contextFor(harness.nextIdentity));

    expect(harness.params.loadChatHistory).not.toHaveBeenCalled();
    expect(harness.pendingRemotePresentation.setPendingSnapshot).not.toHaveBeenCalled();
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("accepts a later settlement generation for the same local save revision", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    const harness = createHarness();
    registerLocalCanonicalHistorySync(sessionId, harness.params.historyData.runtime_history);
    harness.params.historyData = {
      ...harness.params.historyData,
      runtime_history: {
        ...harness.params.historyData.runtime_history,
        settlement_generation: buildSettlementGeneration(5),
      },
    };
    harness.nextIdentity = createRemotePresentationIdentity(harness.params.historyData.runtime_history);

    applySettledHistory(harness.nextIdentity, harness.params, contextFor(harness.nextIdentity));

    expect(harness.params.loadChatHistory).not.toHaveBeenCalled();
    expect(harness.pendingRemotePresentation.setPendingSnapshot).not.toHaveBeenCalled();
    expect(getExpectedSessionRevision(sessionId)).toBe(2);
  });

  it("keeps an unsafe title-only equivalence pending without reopening the mutation gate", () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    closeSessionMutationGate(sessionId);
    const harness = createHarness({ isLoading: true });

    applySettledHistory(harness.nextIdentity, harness.params, contextFor(harness.nextIdentity));

    expect(harness.params.loadChatHistory).not.toHaveBeenCalled();
    expect(harness.pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledWith(
      expect.objectContaining({ sessionId }),
    );
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
    expect(harness.crossTabSessionChangeHints.current.has(sessionId)).toBe(true);
  });
});
