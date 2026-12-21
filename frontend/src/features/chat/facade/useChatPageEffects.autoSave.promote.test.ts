import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { buildMessageId, buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import { useChatPageEffects } from "./useChatPageEffects";
import { createSessionIdentityState, type SessionIdentityState } from "./useChatPageEffects.helpers";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import {
  buildChatHistoryResponse,
  buildMessage,
  buildSessionResponse,
  createParams,
  createTestUserSetting,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";
import { isPromotingSessionId } from "./useChatSessionLifecycle.presentationStatus";

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
    saveSessionRequest: vi.fn(),
  },
}));

describe("useChatPageEffects - auto-save: workflow interactions after first save", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    vi.mocked(chatSessionService.saveSessionRequest).mockResolvedValue({
      session: buildSessionResponse(buildSessionId("session-new"), { title: null }),
      saved_message_count: 2,
      saved_messages: [
        buildMessage("root", null, "user", "hello"),
        buildMessage("child1", "root", "assistant", "reply"),
      ],
    });
  });

  afterEach(() => {
    teardownDomEffectTestEnv();
  });

  it("does not clear workflow interactions when sessionId changes after first auto-save", async () => {
    // Scenario: user sends first message (currentSessionId=undefined, sessionId=undefined),
    // stream finishes and reply-suggestion buttons are shown, then autoSave assigns a new
    // sessionId via navigate.  The session effect re-runs with the new sessionId and calls
    // resetSessionScopedUiState which currently calls clearWorkflowInteractions — causing the
    // buttons to disappear.
    const params = createParams({
      sessionId: undefined,
      currentSessionId: undefined,
      allMessages: [buildMessage("root", null, "user", "hello"), buildMessage("child1", "root", "assistant", "reply")],
      activeMessageId: buildMessageId("child1"),
      setting: createTestUserSetting({
        settings: { chat: { title_generation: { auto_title_generation_enabled: false } } },
      }),
    });

    const { rerender } = renderHook((p: EffectParams) => useChatPageEffects(p), { initialProps: params });

    // Stream finishes: isLoading goes true → false
    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await Promise.resolve();

    // autoSave succeeds and navigate fires with the new sessionId.
    // Simulate the URL update by re-rendering with the new sessionId.
    rerender({
      ...params,
      isLoading: false,
      sessionId: buildSessionId("session-new"),
      currentSessionId: buildSessionId("session-new"),
    });
    await Promise.resolve();

    expect(params.clearWorkflowInteractions).not.toHaveBeenCalled();
  });

  it("marks the new session id as promoting (not a switch) after first auto-save assigns it, regression for new-session-autosave-flicker", async () => {
    // Root-cause regression for the flicker: the promote episode this test observes via
    // sessionIdentityStateRef is exactly what useChatSessionLifecycle reads (via
    // isPromotingSessionId) to keep deriveChatSessionPresentationStatus at "ready" instead of
    // falling through to "loading" while lastSyncedSessionKeyRef is reset for the new id.
    const sessionIdentityStateRef: React.RefObject<SessionIdentityState> = {
      current: createSessionIdentityState(undefined),
    };
    const lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null> = { current: null };
    const newSessionId = buildSessionId("session-new");
    const onSessionPromoted = vi.fn();
    const params = createParams({
      sessionId: undefined,
      currentSessionId: undefined,
      onSessionPromoted,
      allMessages: [buildMessage("root", null, "user", "hello"), buildMessage("child1", "root", "assistant", "reply")],
      activeMessageId: buildMessageId("child1"),
      setting: createTestUserSetting({
        settings: { chat: { title_generation: { auto_title_generation_enabled: false } } },
      }),
      sessionIdentityStateRef,
      lastSyncedSessionKeyRef,
    });

    const { rerender } = renderHook((p: EffectParams) => useChatPageEffects(p), { initialProps: params });

    expect(isPromotingSessionId(sessionIdentityStateRef.current, newSessionId)).toBe(false);

    // Stream finishes: isLoading goes true -> false, triggering auto-save.
    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await Promise.resolve();

    // navigate() fires with the new id; simulate the resulting URL-driven rerender. The settled
    // history for the new session (as useChatHistory would report once its query resolves) is
    // available from this render on, matching real navigation timing.
    const newSessionHistoryData = buildChatHistoryResponse({ id: newSessionId, revision: buildSessionRevision(1) }, [
      buildMessage("root", null, "user", "hello"),
      buildMessage("child1", "root", "assistant", "reply"),
    ]);
    rerender({
      ...params,
      isLoading: false,
      sessionId: newSessionId,
      currentSessionId: newSessionId,
      historyData: newSessionHistoryData,
    });
    await Promise.resolve();
    expect(onSessionPromoted).toHaveBeenCalledExactlyOnceWith(newSessionId);

    // The promote episode is open: this is the exact window where, without the fix, the switch
    // overlay would flash because lastSyncedSessionKeyRef was just reset to null for the new id.
    expect(isPromotingSessionId(sessionIdentityStateRef.current, newSessionId)).toBe(true);
    expect(lastSyncedSessionKeyRef.current).toBeNull();

    // Let the rAF-deferred history apply run and settle the new session's sync mark.
    await vi.advanceTimersByTimeAsync(16);

    expect(lastSyncedSessionKeyRef.current).toEqual({
      kind: "session",
      sessionId: newSessionId,
      identity: {
        session: newSessionId,
        revision: buildSessionRevision(1),
        settlementGeneration: 1,
        selection: { kind: "empty" },
      },
      provenance: "initial",
    });
  });
});
