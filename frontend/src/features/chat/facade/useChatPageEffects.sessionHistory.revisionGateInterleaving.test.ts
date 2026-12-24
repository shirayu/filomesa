import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  closeSessionMutationGate,
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { CHAT_SESSION_CHANGED_MUTATION, type ChatSessionChangedMutation } from "@/services/crossTabEvents";
import { buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import { type SessionHistorySyncMark, syncSessionHistoryState } from "./useChatPageEffects.sessionHistory";
import { buildChatHistoryResponse, buildMessage } from "./useChatPageEffects.testUtils";

/**
 * Production-wiring proof for the graph/title interleaving contract
 * (`revisionFreshnessInterleavingContract.ts`'s `GRAPH_TITLE_INTERLEAVING_ROWS`), exercised through
 * `syncSessionHistoryState`, the sole production accepted-apply chokepoint. This is not a
 * re-derivation of that fixture's expected values; it independently drives the production gate
 * (chatSaveCoordinator.ts) and history-apply function to observe the same outcomes the fixture
 * fixes: no old tree is ever committed together with a new revision, and only a settled runtime
 * history accepted apply reopens the gate.
 */
describe("syncSessionHistoryState: graph/title interleaving through the production gate", () => {
  const sessionId = buildSessionId("interleaving-session");

  const rootMessage = buildMessage("root", null, "user", "root");
  const childMessage = buildMessage("child1", "root", "assistant", "old assistant");
  const currentMessages: Message[] = [rootMessage, childMessage];
  const currentMessagesAsResponses: ChatMessageResponse[] = currentMessages;
  const newBranchMessages: ChatMessageResponse[] = [
    ...currentMessagesAsResponses,
    buildMessage("edited", "root", "user", "edited"),
    buildMessage("assistant-2", "edited", "assistant", "new assistant answer"),
  ];

  const createHarness = (changedMutation?: ChatSessionChangedMutation) => {
    const loadChatHistory = vi.fn();
    const crossTabSessionChangeHints = {
      current: new Map<SessionId, ChatSessionChangedMutation>(changedMutation ? [[sessionId, changedMutation]] : []),
    };
    const lastSyncedSessionKeyRef: { current: SessionHistorySyncMark | null } = { current: null };
    const pendingActiveMessageIdAfterDeleteRef: { current: MessageId | null | undefined } = { current: undefined };
    const preservedActiveMessageIdRef: { current: MessageId | null | undefined } = { current: undefined };
    const historyLoadFrameRef: { current: number | null } = { current: null };

    const runSync = (messages: ChatMessageResponse[], revision: number) => {
      syncSessionHistoryState({
        sessionId,
        isTempMode: false,
        isLoading: false,
        historyData: buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(revision) }, messages),
        clearChat: vi.fn(),
        setCurrentSessionId: vi.fn(),
        loadChatHistory,
        pendingActiveMessageIdAfterDeleteRef,
        preservedActiveMessageIdRef,
        historyLoadFrameRef,
        lastSyncedSessionKeyRef,
        crossTabSessionChangeHints,
        visibleMessages: currentMessages,
      });
    };

    return { loadChatHistory, crossTabSessionChangeHints, runSync };
  };

  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
    if (typeof window !== "undefined") {
      vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback: FrameRequestCallback) => {
        callback(0);
        return 1;
      });
    }
  });

  it("graph-hint-lost-then-title-hint: keeps the gate closed and never applies a title-only hint's tree until the settled history actually differs", () => {
    // A graph hint was missed entirely (no event observed), so no mutation kind is recorded, but the
    // session's gate could still be closed by a prior conflict/hint for this same session.
    closeSessionMutationGate(sessionId);
    const harness = createHarness(CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED);

    // The title hint's settled runtime history recovery must fetch the full tree (including the
    // missed graph change), not just what the title-only shortcut would assume unchanged.
    harness.runSync(newBranchMessages, 5);

    expect(harness.loadChatHistory).toHaveBeenCalledWith(newBranchMessages, null);
    expect(getExpectedSessionRevision(sessionId)).toBe(5);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("graph-then-title: both recoveries commit tree and revision together only on the later settled response", () => {
    closeSessionMutationGate(sessionId);
    const harness = createHarness(CHAT_SESSION_CHANGED_MUTATION.SAVED);

    // Graph hint's recovery lands first with a stale intermediate snapshot equal to current state
    // plus the graph change; gate reopens only here since this is itself a settled accepted apply.
    harness.runSync(newBranchMessages, 4);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(getExpectedSessionRevision(sessionId)).toBe(4);

    // A subsequent title hint (recorded after the graph recovery already committed) still requires
    // its own settled accepted apply; it must not regress the gate or apply a stale tree.
    closeSessionMutationGate(sessionId);
    harness.crossTabSessionChangeHints.current.set(sessionId, CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED);
    harness.runSync(newBranchMessages, 5);
    expect(getExpectedSessionRevision(sessionId)).toBe(5);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("mutation-during-recovery: a persisted mutation attempted while the gate is closed is rejected, never racing the in-flight recovery", async () => {
    const { runPersistedSessionMutation } = await import("@/features/chat/sessions/chatSaveCoordinator");
    closeSessionMutationGate(sessionId);

    await expect(runPersistedSessionMutation(sessionId, vi.fn())).rejects.toThrow("Persisted mutation gate is closed");

    const harness = createHarness(CHAT_SESSION_CHANGED_MUTATION.SAVED);
    harness.runSync(newBranchMessages, 6);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);

    await expect(runPersistedSessionMutation(sessionId, async (expectedRevision) => expectedRevision)).resolves.toBe(6);
  });
});
