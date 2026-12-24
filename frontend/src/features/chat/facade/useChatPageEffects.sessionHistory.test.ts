import { renderHook } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { resetChatSaveCoordinatorForTest } from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { buildMessageId, buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import type { MessageId } from "@/types/semantic-types.gen";
import { REMOTE_PRESENTATION_PROVENANCE } from "./remotePresentationContract";
import { useChatPageEffects } from "./useChatPageEffects";
import { type SessionHistorySyncMark, syncSessionHistoryState } from "./useChatPageEffects.sessionHistory";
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

describe("useChatPageEffects - session history", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    resetChatSaveCoordinatorForTest();
    vi.mocked(chatSessionService.saveSession).mockResolvedValue({
      session: buildSessionResponse(buildSessionId("session-1")),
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

  it("falls back to latest leaf when preservedActiveMessageIdRef is no longer a leaf", async () => {
    const params = createParams();
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false });
    await Promise.resolve();

    const historyMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("child1", "root", "assistant", "old assistant"),
      buildMessage("grandchild-db", "child1", "assistant", "new assistant"),
    ];

    rerender({
      ...params,
      isLoading: false,
      historyData: buildChatHistoryResponse({ id: buildSessionId("session-1"), title: null }, historyMessages),
    });

    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).toHaveBeenCalledWith(historyMessages, null);
  });

  it("keeps preservedActiveMessageIdRef when it remains a leaf", async () => {
    const params = createParams({ preservedActiveMessageIdRef: { current: buildMessageId("child1") } });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    const historyMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("child1", "root", "assistant", "old assistant"),
    ];

    rerender({
      ...params,
      isLoading: false,
      historyData: buildChatHistoryResponse({ id: buildSessionId("session-1"), title: null }, historyMessages),
    });

    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).toHaveBeenCalledWith(historyMessages, null);
  });

  it("prioritizes pendingActiveMessageIdAfterDeleteRef and clears stale preserved id", () => {
    const pendingRef: { current: MessageId | null | undefined } = { current: buildMessageId("delete-target") };
    const preservedRef: { current: MessageId | null | undefined } = { current: buildMessageId("stale-preserved") };
    const historyMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("delete-target", "root", "assistant", "assistant"),
    ];

    const params = createParams({
      isLoading: false,
      historyData: buildChatHistoryResponse({ id: buildSessionId("session-1"), title: null }, historyMessages),
      pendingActiveMessageIdAfterDeleteRef: pendingRef,
      preservedActiveMessageIdRef: preservedRef,
    });

    renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).toHaveBeenCalledWith(historyMessages, buildMessageId("delete-target"));
    expect(pendingRef.current).toBeUndefined();
    expect(preservedRef.current).toBeUndefined();
  });

  it("does not cause infinite re-render when clearActivityLogs and clearError are real useState setters", () => {
    let renderCount = 0;

    const { result } = renderHook(() => {
      renderCount++;
      const [, setLogs] = useState<ActivityLogEntry[]>([]);
      const [, setError] = useState(null);
      const clearActivityLogs = () => setLogs([]);
      const clearError = () => setError(null);

      useChatPageEffects({
        ...createParams(),
        sessionId: buildSessionId("session-x"),
        clearActivityLogs,
        clearError,
      });

      return renderCount;
    });

    vi.advanceTimersByTime(50);

    expect(result.current).toBeLessThan(5);
  });

  it("ignores stale history data from a previous session while waiting for the new session history", () => {
    const session1Messages = [buildMessage("root-1", null, "user", "session-1")];
    const session2Messages = [buildMessage("root-2", null, "user", "session-2")];
    const session3Messages = [buildMessage("root-3", null, "user", "session-3")];
    const params = createParams({
      isLoading: false,
      sessionId: buildSessionId("session-1"),
      currentSessionId: buildSessionId("session-1"),
      historyData: buildChatHistoryResponse({ id: buildSessionId("session-1"), title: null }, session1Messages),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledWith(session1Messages, null);
    vi.mocked(params.loadChatHistory).mockClear();

    rerender({
      ...params,
      sessionId: buildSessionId("session-2"),
      currentSessionId: buildSessionId("session-2"),
      historyData: buildChatHistoryResponse({ id: buildSessionId("session-1"), title: null }, session1Messages),
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).not.toHaveBeenCalled();

    rerender({
      ...params,
      sessionId: buildSessionId("session-2"),
      currentSessionId: buildSessionId("session-2"),
      historyData: buildChatHistoryResponse({ id: buildSessionId("session-2"), title: null }, session2Messages),
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledWith(session2Messages, null);
    vi.mocked(params.loadChatHistory).mockClear();

    rerender({
      ...params,
      sessionId: buildSessionId("session-3"),
      currentSessionId: buildSessionId("session-3"),
      historyData: buildChatHistoryResponse({ id: buildSessionId("session-2"), title: null }, session2Messages),
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).not.toHaveBeenCalled();

    rerender({
      ...params,
      sessionId: buildSessionId("session-3"),
      currentSessionId: buildSessionId("session-3"),
      historyData: buildChatHistoryResponse({ id: buildSessionId("session-3"), title: null }, session3Messages),
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledWith(session3Messages, null);
  });

  it("does not mark a session as synced before the scheduled history load actually runs", () => {
    const session2Messages = [buildMessage("root-2", null, "user", "session-2")];
    const refreshedSession2Messages = [
      buildMessage("root-2", null, "user", "session-2"),
      buildMessage("child-2", "root-2", "assistant", "session-2-refresh"),
    ];
    const params = createParams({
      isLoading: false,
      sessionId: buildSessionId("session-1"),
      currentSessionId: buildSessionId("session-1"),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({
      ...params,
      sessionId: buildSessionId("session-2"),
      currentSessionId: buildSessionId("session-2"),
      historyData: buildChatHistoryResponse({ id: buildSessionId("session-2"), title: null }, session2Messages),
    });

    rerender({
      ...params,
      sessionId: buildSessionId("session-2"),
      currentSessionId: buildSessionId("session-2"),
      historyData: buildChatHistoryResponse(
        { id: buildSessionId("session-2"), title: null },
        refreshedSession2Messages,
      ),
    });

    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).toHaveBeenCalledTimes(1);
    expect(params.loadChatHistory).toHaveBeenCalledWith(refreshedSession2Messages, null);
  });

  it("reloads same-session history when a cross-tab refetch adds a sibling branch", () => {
    const initialMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("assistant-1", "root", "assistant", "old assistant"),
    ];
    const siblingMessages = [...initialMessages, buildMessage("assistant-2", "root", "assistant", "sibling assistant")];
    const params = createParams({
      isLoading: false,
      historyData: buildChatHistoryResponse(
        { id: buildSessionId("session-1"), title: null, revision: buildSessionRevision(1) },
        initialMessages,
      ),
      preservedActiveMessageIdRef: { current: buildMessageId("assistant-1") },
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledWith(initialMessages, null);
    vi.mocked(params.loadChatHistory).mockClear();

    rerender({
      ...params,
      isLoading: false,
      historyData: buildChatHistoryResponse(
        { id: buildSessionId("session-1"), title: null, revision: buildSessionRevision(2) },
        siblingMessages,
      ),
    });

    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).toHaveBeenCalledWith(siblingMessages, null);
  });

  it("defers same-session history refresh while a stream is loading", () => {
    const initialMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("assistant-1", "root", "assistant", "old assistant"),
    ];
    const refreshedMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("assistant-1", "root", "assistant", "old assistant"),
      buildMessage("assistant-2", "assistant-1", "assistant", "refreshed assistant"),
    ];
    const params = createParams({
      isLoading: false,
      historyData: buildChatHistoryResponse(
        { id: buildSessionId("session-1"), title: null, revision: buildSessionRevision(1) },
        initialMessages,
      ),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledWith(initialMessages, null);
    vi.mocked(params.loadChatHistory).mockClear();

    rerender({
      ...params,
      isLoading: true,
      historyData: buildChatHistoryResponse(
        { id: buildSessionId("session-1"), title: "Generated title", revision: buildSessionRevision(2) },
        refreshedMessages,
      ),
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).not.toHaveBeenCalled();

    rerender({
      ...params,
      isLoading: false,
      historyData: buildChatHistoryResponse(
        { id: buildSessionId("session-1"), title: "Generated title", revision: buildSessionRevision(2) },
        refreshedMessages,
      ),
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledWith(refreshedMessages, null);
  });

  it.each(["session-1", "temp", " "] as const)(
    "keeps temp and persisted session sync marks distinct for session id %j",
    (rawSessionId) => {
      const sessionId = buildSessionId(rawSessionId);
      const lastSyncedSessionKeyRef: { current: SessionHistorySyncMark | null } = { current: null };
      const pendingActiveMessageIdAfterDeleteRef: { current: MessageId | null | undefined } = { current: undefined };
      const preservedActiveMessageIdRef: { current: MessageId | null | undefined } = { current: undefined };
      const historyLoadFrameRef: { current: number | null } = { current: null };
      const onSessionHistorySyncMarkChange = vi.fn();
      const sessionMessages = [buildMessage("root", null, "user", `history for ${rawSessionId}`)];
      const baseParams = {
        isLoading: false,
        clearChat: vi.fn(),
        setCurrentSessionId: vi.fn(),
        loadChatHistory: vi.fn(),
        pendingActiveMessageIdAfterDeleteRef,
        preservedActiveMessageIdRef,
        historyLoadFrameRef,
        lastSyncedSessionKeyRef,
        onSessionHistorySyncMarkChange,
      };

      syncSessionHistoryState({
        ...baseParams,
        sessionId: undefined,
        isTempMode: true,
        historyData: undefined,
      });

      expect(baseParams.clearChat).toHaveBeenCalledTimes(1);
      expect(lastSyncedSessionKeyRef.current).toEqual({ kind: "temp" });
      expect(onSessionHistorySyncMarkChange).toHaveBeenLastCalledWith({ kind: "temp" });

      syncSessionHistoryState({
        ...baseParams,
        sessionId,
        isTempMode: false,
        historyData: buildChatHistoryResponse({ id: sessionId, title: null }, sessionMessages),
      });
      vi.advanceTimersByTime(20);

      expect(baseParams.loadChatHistory).toHaveBeenCalledWith(sessionMessages, null);
      expect(lastSyncedSessionKeyRef.current).toEqual({
        kind: "session",
        sessionId,
        identity: {
          session: sessionId,
          revision: buildSessionRevision(1),
          settlementGeneration: 1,
          selection: { kind: "empty" },
        },
        provenance: REMOTE_PRESENTATION_PROVENANCE.initial,
      });
      expect(onSessionHistorySyncMarkChange).toHaveBeenLastCalledWith(lastSyncedSessionKeyRef.current);

      vi.mocked(baseParams.clearChat).mockClear();
      syncSessionHistoryState({
        ...baseParams,
        sessionId: undefined,
        isTempMode: true,
        historyData: undefined,
      });

      expect(baseParams.clearChat).toHaveBeenCalledTimes(1);
      expect(lastSyncedSessionKeyRef.current).toEqual({ kind: "temp" });
    },
  );
});
