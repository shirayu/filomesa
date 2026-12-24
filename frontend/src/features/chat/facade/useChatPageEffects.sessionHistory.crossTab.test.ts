import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  getExpectedSessionRevision,
  resetChatSaveCoordinatorForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { registerCrossTabEventService } from "@/services/crossTabEventBus";
import {
  CHAT_SESSION_CHANGED_MUTATION,
  CROSS_TAB_EVENT_TYPE,
  type CrossTabEvent,
  type CrossTabEventHandler,
  type CrossTabEventService,
  type CrossTabEventType,
} from "@/services/crossTabEvents";
import { isCrossTabEventOfType } from "@/services/crossTabEvents.contract";
import { buildMessageId, buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import {
  type MessageId,
  parseCrossTabEventId,
  parseCrossTabSourceId,
  type SessionId,
} from "@/types/semantic-types.gen";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  buildChatHistoryResponse,
  buildMessage,
  buildSessionResponse,
  createParams,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
  },
}));

// Delivers publishes to local subscribers synchronously, simulating an event that arrived from
// another tab (the real BroadcastChannel-backed service never loops an event back to its own
// publisher, so tests that need to observe this tab's own cross-tab subscriber must use a fake).
const createFakeCrossTabEventService = (): CrossTabEventService => {
  const handlers = new Map<CrossTabEventType, Set<CrossTabEventHandler>>();
  return {
    sourceTabId: parseCrossTabSourceId("other-tab"),
    publish: (event: CrossTabEvent) => {
      const envelope = {
        crossTabEventId: parseCrossTabEventId(`event-${Math.random()}`),
        sourceTabId: parseCrossTabSourceId("another-tab"),
        createdAt: Date.now(),
        ...event,
      };
      for (const handler of handlers.get(event.type) ?? []) {
        handler(envelope);
      }
    },
    subscribe: <TType extends CrossTabEventType>(type: TType, handler: CrossTabEventHandler<TType>) => {
      const bucket = handlers.get(type) ?? new Set<CrossTabEventHandler>();
      const typedHandler: CrossTabEventHandler = (envelope) => {
        if (isCrossTabEventOfType(envelope, type)) void handler(envelope);
      };
      bucket.add(typedHandler);
      handlers.set(type, bucket);
      return () => {
        bucket.delete(typedHandler);
      };
    },
    close: () => {
      handlers.clear();
    },
  };
};

const publishSessionChangedFromAnotherTab = (service: CrossTabEventService, sessionId: SessionId) => {
  service.publish({
    type: CROSS_TAB_EVENT_TYPE.CHAT_SESSION_CHANGED,
    payload: { sessionId, mutation: CHAT_SESSION_CHANGED_MUTATION.SAVED },
  });
};

describe("useChatPageEffects - session history - cross-tab convergence", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    resetChatSaveCoordinatorForTest();
    vi.mocked(chatSessionService.saveSession).mockResolvedValue({
      session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
      saved_message_count: 3,
      saved_messages: [
        buildMessage("root", null, "user", "root"),
        buildMessage("child1", "root", "assistant", "old assistant"),
        buildMessage("grandchild-db", "child1", "assistant", "new assistant"),
      ],
    });
  });

  afterEach(() => {
    teardownDomEffectTestEnv();
  });

  it("converges edited user message, generated assistant, and revision from another tab's edit-and-submit terminal", () => {
    const sessionId: SessionId = buildSessionId("session-1");
    const originalUserMessages = [
      buildMessage("root", null, "user", "original question"),
      buildMessage("assistant-1", "root", "assistant", "original assistant answer"),
    ];
    // Tab A's edit-and-submit terminal appends a new sibling branch (edited user message plus a
    // newly generated assistant response) under a new revision. assistant-1 (this tab's own,
    // pre-convergence active leaf) remains a leaf in the converged tree too, so a same-tab refetch
    // would ordinarily keep it active via preservedActiveMessageIdRef. Tab B only learns about tab A's
    // change through the cross-tab CHAT_SESSION_CHANGED hint, which must override that same-tab
    // preservation and converge to the newly generated branch instead.
    const convergedMessages = [
      ...originalUserMessages,
      buildMessage("edited-question", "root", "user", "edited question"),
      buildMessage("assistant-2", "edited-question", "assistant", "newly generated assistant answer"),
    ];
    const crossTabEventService = createFakeCrossTabEventService();
    const unregister = registerCrossTabEventService(crossTabEventService);
    try {
      const params = createParams({
        isLoading: false,
        sessionId,
        currentSessionId: sessionId,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(3) }),
          originalUserMessages,
        ),
      });
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      vi.advanceTimersByTime(20);
      expect(params.loadChatHistory).toHaveBeenCalledWith(originalUserMessages, null);
      expect(getExpectedSessionRevision(sessionId)).toBe(3);
      vi.mocked(params.loadChatHistory).mockClear();

      // Simulate tab A's edit-and-submit terminal publishing the cross-tab hint before this tab's
      // canonical refetch resolves with the converged history.
      act(() => publishSessionChangedFromAnotherTab(crossTabEventService, sessionId));

      rerender({
        ...params,
        isLoading: false,
        preservedActiveMessageIdRef: { current: buildMessageId("assistant-1") },
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(4) }),
          convergedMessages,
        ),
      });

      vi.advanceTimersByTime(20);

      // Explicit null activeId: preferLatestLeaf bypassed the still-valid assistant-1 preserved leaf
      // and delegated to latest-leaf selection, landing on the newly generated assistant-2 branch.
      expect(params.loadChatHistory).toHaveBeenCalledWith(convergedMessages, null);
      expect(getExpectedSessionRevision(sessionId)).toBe(4);
    } finally {
      unregister();
    }
  });

  it("keeps a pending cross-tab hint alive across an unrelated same-tab delete sync so it still converges once the real refetch lands", () => {
    const sessionId: SessionId = buildSessionId("session-1");
    const originalMessages = [
      buildMessage("root", null, "user", "original question"),
      buildMessage("assistant-1", "root", "assistant", "original assistant answer"),
    ];
    const convergedMessages = [
      ...originalMessages,
      buildMessage("edited-question", "root", "user", "edited question"),
      buildMessage("assistant-2", "edited-question", "assistant", "newly generated assistant answer"),
    ];
    const crossTabEventService = createFakeCrossTabEventService();
    const unregister = registerCrossTabEventService(crossTabEventService);
    try {
      const pendingActiveMessageIdAfterDeleteRef: { current: MessageId | null | undefined } = { current: undefined };
      const params = createParams({
        isLoading: false,
        sessionId,
        currentSessionId: sessionId,
        pendingActiveMessageIdAfterDeleteRef,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(3) }),
          originalMessages,
        ),
      });
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      vi.advanceTimersByTime(20);
      vi.mocked(params.loadChatHistory).mockClear();

      // Another tab's edit-and-submit publishes the hint, but this tab's own history refetch has
      // not resolved with the converged data yet: historyData below is unchanged (still revision 3).
      act(() => publishSessionChangedFromAnotherTab(crossTabEventService, sessionId));

      // A same-tab delete happens to race in before the cross-tab refetch resolves.
      pendingActiveMessageIdAfterDeleteRef.current = buildMessageId("assistant-1");
      rerender({
        ...params,
        isLoading: false,
        pendingActiveMessageIdAfterDeleteRef,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(3) }),
          originalMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      // The pending delete takes priority for this pass (matching loadHistoryWithPreferredActiveId's
      // own precedence), and the still-stale data must not consume the cross-tab hint.
      expect(params.loadChatHistory).toHaveBeenCalledWith(originalMessages, buildMessageId("assistant-1"));
      vi.mocked(params.loadChatHistory).mockClear();

      // The real cross-tab refetch now resolves with the converged data.
      rerender({
        ...params,
        isLoading: false,
        pendingActiveMessageIdAfterDeleteRef: { current: undefined },
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(4) }),
          convergedMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      expect(params.loadChatHistory).toHaveBeenCalledWith(convergedMessages, null);
    } finally {
      unregister();
    }
  });

  it("keeps a pending cross-tab hint alive when a same-tab delete's own refetch lands new data in the same pass", () => {
    // Distinguishes this from "keeps a pending cross-tab hint alive across an unrelated same-tab
    // delete sync..." above: there historyData stayed stale (revision 3) while the delete was
    // pending. Here the delete's own invalidate+refetch resolves with genuinely new data (revision
    // 4, a different syncKey) in the very same pass pendingActiveMessageIdAfterDeleteRef is set. Both
    // the pending-delete trigger and the "genuinely new data" gate on preferLatestLeaf are
    // satisfied simultaneously, but loadHistoryWithPreferredActiveId still gives the pending
    // delete priority, so preferLatestLeaf's effect (latest-leaf selection) is never actually
    // applied in this pass and the hint must not be consumed here either.
    const sessionId: SessionId = buildSessionId("session-1");
    const originalMessages = [
      buildMessage("root", null, "user", "original question"),
      buildMessage("assistant-1", "root", "assistant", "original assistant answer"),
    ];
    const afterDeleteMessages = [buildMessage("root", null, "user", "original question")];
    const convergedMessages = [
      ...originalMessages,
      buildMessage("edited-question", "root", "user", "edited question"),
      buildMessage("assistant-2", "edited-question", "assistant", "newly generated assistant answer"),
    ];
    const crossTabEventService = createFakeCrossTabEventService();
    const unregister = registerCrossTabEventService(crossTabEventService);
    try {
      const pendingActiveMessageIdAfterDeleteRef: { current: MessageId | null | undefined } = { current: undefined };
      const params = createParams({
        isLoading: false,
        sessionId,
        currentSessionId: sessionId,
        pendingActiveMessageIdAfterDeleteRef,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(3) }),
          originalMessages,
        ),
      });
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      vi.advanceTimersByTime(20);
      vi.mocked(params.loadChatHistory).mockClear();

      // Another tab's edit-and-submit publishes the hint; this tab's own convergence refetch has
      // not resolved yet.
      act(() => publishSessionChangedFromAnotherTab(crossTabEventService, sessionId));

      // A same-tab delete's own invalidate+refetch resolves with new data (revision 4) in the same
      // pass the pending delete id is set. This is NOT the other tab's convergence data.
      pendingActiveMessageIdAfterDeleteRef.current = buildMessageId("assistant-1");
      rerender({
        ...params,
        isLoading: false,
        pendingActiveMessageIdAfterDeleteRef,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(4) }),
          afterDeleteMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      expect(params.loadChatHistory).toHaveBeenCalledWith(afterDeleteMessages, buildMessageId("assistant-1"));
      vi.mocked(params.loadChatHistory).mockClear();

      // The real cross-tab convergence data now lands. The hint must have survived the delete pass
      // above and converge to the latest leaf here.
      rerender({
        ...params,
        isLoading: false,
        pendingActiveMessageIdAfterDeleteRef: { current: undefined },
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(5) }),
          convergedMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      expect(params.loadChatHistory).toHaveBeenCalledWith(convergedMessages, null);
    } finally {
      unregister();
    }
  });

  it("defers a same-session cross-tab refetch while this tab owns an in-flight stream buffer", () => {
    const sessionId: SessionId = buildSessionId("session-1");
    const streamingMessages = [
      buildMessage("root", null, "user", "stream prompt"),
      buildMessage("assistant-local", "root", "assistant", "local stream buffer"),
    ];
    const convergedMessages = [
      buildMessage("root", null, "user", "stream prompt"),
      buildMessage("assistant-canonical", "root", "assistant", "canonical terminal answer"),
    ];
    const crossTabEventService = createFakeCrossTabEventService();
    const unregister = registerCrossTabEventService(crossTabEventService);
    try {
      const params = createParams({
        isLoading: false,
        sessionId,
        currentSessionId: sessionId,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(3) }),
          streamingMessages,
        ),
      });
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      vi.advanceTimersByTime(20);
      expect(params.loadChatHistory).toHaveBeenCalledWith(streamingMessages, null);
      vi.mocked(params.loadChatHistory).mockClear();

      act(() => publishSessionChangedFromAnotherTab(crossTabEventService, sessionId));

      rerender({
        ...params,
        isLoading: true,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(4) }),
          convergedMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      expect(params.loadChatHistory).not.toHaveBeenCalled();

      rerender({
        ...params,
        isLoading: false,
        preservedActiveMessageIdRef: { current: buildMessageId("assistant-local") },
        historyData: buildChatHistoryResponse(
          buildSessionResponse(buildSessionId("session-1"), { revision: buildSessionRevision(4) }),
          convergedMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      expect(params.loadChatHistory).toHaveBeenCalledWith(convergedMessages, null);
    } finally {
      unregister();
    }
  });
});
