import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { buildMessageId, buildPartId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { FINISH_REASON } from "@/types/api/contracts.gen";
import { useChatPageEffects } from "./useChatPageEffects";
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

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
    saveSessionRequest: vi.fn(),
  },
}));

describe("useChatPageEffects - auto-save", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    vi.mocked(chatSessionService.saveSessionRequest).mockResolvedValue({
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

  it("passes the saved message snapshot to the title-generation intent after auto-save", async () => {
    const saveMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("child1", "root", "assistant", "answer"),
    ];
    const triggerSavedSession = vi.fn().mockResolvedValue(undefined);
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: saveMessages,
      setting: createTestUserSetting({
        settings: { chat: { title_generation: { auto_title_generation_enabled: true } } },
      }),
      triggerSavedSession,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await Promise.resolve();
    await Promise.resolve();

    expect(triggerSavedSession).toHaveBeenCalledWith(buildSessionId("session-1"), saveMessages);
  });

  it("does not full-replace history when same-revision session data changes after auto-save", async () => {
    const initialHistoryMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("child1", "root", "assistant", "old assistant"),
    ];
    const params = createParams({
      currentSessionId: undefined,
      isLoading: false,
      historyData: buildChatHistoryResponse(
        buildSessionResponse(buildSessionId("session-1"), { title: null }),
        initialHistoryMessages,
      ),
    });
    params.queryClient.setQueryData(
      CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      buildChatHistoryResponse(
        buildSessionResponse(buildSessionId("session-1"), { title: null }),
        initialHistoryMessages,
      ),
    );
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledWith(initialHistoryMessages, null);
    vi.mocked(params.loadChatHistory).mockClear();

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await Promise.resolve();
    expect(params.queryClient.setQueryData).toHaveBeenCalledWith(
      CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      expect.objectContaining({
        export_info: expect.objectContaining({ format_version: "3.0", exported_at: expect.any(String) }),
        session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
        runtime_history: expect.objectContaining({
          messages: [
            buildMessage("root", null, "user", "root"),
            buildMessage("child1", "root", "assistant", "old assistant"),
            buildMessage("grandchild-db", "child1", "assistant", "new assistant"),
          ],
        }),
        workflow_execution_history: { entries: [], next_cursor: null },
      }),
    );

    rerender({
      ...params,
      isLoading: false,
      generationFinalizedVersion: 1,
      historyData: buildChatHistoryResponse(buildSessionResponse(buildSessionId("session-1"), { title: null }), [
        buildMessage("root", null, "user", "root"),
        buildMessage("child1", "root", "assistant", "old assistant"),
        buildMessage("grandchild-db", "child1", "assistant", "new assistant"),
      ]),
    });

    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).not.toHaveBeenCalled();
  });

  it("does not reapply same-revision history data after auto-save", async () => {
    const initialHistoryMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("child1", "root", "assistant", "old assistant"),
    ];
    const params = createParams({
      currentSessionId: undefined,
      isLoading: false,
      historyData: buildChatHistoryResponse(
        buildSessionResponse(buildSessionId("session-1"), { title: null }),
        initialHistoryMessages,
      ),
    });
    params.queryClient.setQueryData(
      CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      buildChatHistoryResponse(
        buildSessionResponse(buildSessionId("session-1"), { title: null }),
        initialHistoryMessages,
      ),
    );
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledWith(initialHistoryMessages, null);
    vi.mocked(params.loadChatHistory).mockClear();

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await Promise.resolve();
    expect(params.queryClient.setQueryData).toHaveBeenCalledWith(
      CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      expect.objectContaining({
        export_info: expect.objectContaining({ format_version: "3.0", exported_at: expect.any(String) }),
        session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
        runtime_history: expect.objectContaining({
          messages: [
            buildMessage("root", null, "user", "root"),
            buildMessage("child1", "root", "assistant", "old assistant"),
            buildMessage("grandchild-db", "child1", "assistant", "new assistant"),
          ],
        }),
        workflow_execution_history: { entries: [], next_cursor: null },
      }),
    );

    rerender({
      ...params,
      isLoading: false,
      generationFinalizedVersion: 1,
      historyData: buildChatHistoryResponse(buildSessionResponse(buildSessionId("session-1"), { title: null }), [
        buildMessage("root", null, "user", "root"),
        buildMessage("child1", "root", "assistant", "old assistant"),
        buildMessage("grandchild-db", "child1", "assistant", "new assistant"),
      ]),
    });

    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).not.toHaveBeenCalled();
  });

  it("invalidates workflow execution history for the saved session after auto-save", async () => {
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await Promise.resolve();

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(buildSessionId("session-1")),
    });
  });

  it("invalidates workflow execution history with the newly assigned session id after first save", async () => {
    vi.mocked(chatSessionService.saveSessionRequest).mockResolvedValueOnce({
      session: buildSessionResponse(buildSessionId("session-new"), { title: null }),
      saved_message_count: 3,
      saved_messages: [
        buildMessage("root", null, "user", "root"),
        buildMessage("child1", "root", "assistant", "old assistant"),
        buildMessage("grandchild-db", "child1", "assistant", "new assistant"),
      ],
    });
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await Promise.resolve();

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(buildSessionId("session-new")),
    });
  });

  it("saves finalized aborted partial for an unsaved chat", async () => {
    const abortedAssistant = {
      ...buildMessage("temp-assistant", "root", "assistant", "partial"),
      generation_result: { finish_reason: FINISH_REASON.ABORTED },
    };
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: [buildMessage("root", null, "user", "root"), abortedAssistant],
      activeMessageId: buildMessageId("temp-assistant"),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, generationFinalizedVersion: 1 });
    await Promise.resolve();

    expect(chatSessionService.saveSessionRequest).toHaveBeenCalledWith(
      expect.objectContaining({
        messages: expect.arrayContaining([
          expect.objectContaining({
            id: buildMessageId("temp-assistant"),
            generation_result: { finish_reason: FINISH_REASON.ABORTED },
          }),
        ]),
      }),
    );
  });

  it("does not snapshot auto-save existing persisted sessions on generation finalization", async () => {
    const params = createParams({
      currentSessionId: buildSessionId("session-1"),
      sessionId: buildSessionId("session-1"),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, generationFinalizedVersion: 1 });
    await Promise.resolve();

    expect(chatSessionService.saveSessionRequest).not.toHaveBeenCalled();
  });

  it("applies only latest auto-save result during rapid consecutive saves", async () => {
    const deferredResolvers: Array<(value: Awaited<ReturnType<typeof chatSessionService.saveSession>>) => void> = [];
    vi.mocked(chatSessionService.saveSessionRequest).mockImplementation(
      () =>
        new Promise((resolve) => {
          deferredResolvers.push(resolve);
        }),
    );

    const firstMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("temp-a", "root", "assistant", "answer-a"),
    ];
    const secondMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("temp-b", "root", "assistant", "answer-b"),
    ];
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: firstMessages,
      activeMessageId: buildMessageId("temp-a"),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({
      ...params,
      isLoading: false,
      generationFinalizedVersion: 1,
      allMessages: firstMessages,
      activeMessageId: buildMessageId("temp-a"),
    });
    rerender({
      ...params,
      isLoading: true,
      generationFinalizedVersion: 1,
      allMessages: secondMessages,
      activeMessageId: buildMessageId("temp-b"),
    });
    rerender({
      ...params,
      isLoading: false,
      generationFinalizedVersion: 2,
      allMessages: secondMessages,
      activeMessageId: buildMessageId("temp-b"),
    });

    deferredResolvers[0]?.({
      session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
      saved_message_count: 2,
      saved_messages: [firstMessages[0], { ...firstMessages[1]!, id: buildMessageId("db-a") }],
    });
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();

    expect(params.applyCanonicalMessage).not.toHaveBeenCalled();
    expect(deferredResolvers).toHaveLength(2);

    deferredResolvers[1]?.({
      session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
      saved_message_count: 2,
      saved_messages: [secondMessages[0], { ...secondMessages[1]!, id: buildMessageId("db-b") }],
    });
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();

    expect(params.applyCanonicalMessage).toHaveBeenCalledWith(buildMessageId("temp-b"), {
      ...secondMessages[1]!,
      id: buildMessageId("db-b"),
    });
  });

  it("ignores stale auto-save error when a newer save is already in flight", async () => {
    const deferredResolvers: Array<(value: Awaited<ReturnType<typeof chatSessionService.saveSession>>) => void> = [];
    const deferredRejectors: Array<(reason?: unknown) => void> = [];
    vi.mocked(chatSessionService.saveSessionRequest).mockImplementation(
      () =>
        new Promise((resolve, reject) => {
          deferredResolvers.push(resolve);
          deferredRejectors.push(reject);
        }),
    );

    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    const firstMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("temp-a", "root", "assistant", "answer-a"),
    ];
    const secondMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("temp-b", "root", "assistant", "answer-b"),
    ];
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: firstMessages,
      activeMessageId: buildMessageId("temp-a"),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({
      ...params,
      isLoading: false,
      generationFinalizedVersion: 1,
      allMessages: firstMessages,
      activeMessageId: buildMessageId("temp-a"),
    });
    rerender({
      ...params,
      isLoading: true,
      generationFinalizedVersion: 1,
      allMessages: secondMessages,
      activeMessageId: buildMessageId("temp-b"),
    });
    rerender({
      ...params,
      isLoading: false,
      generationFinalizedVersion: 2,
      allMessages: secondMessages,
      activeMessageId: buildMessageId("temp-b"),
    });

    deferredRejectors[0]?.(new Error("stale-save-failure"));
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();

    expect(params.saveStatusController.markError).not.toHaveBeenCalled();
    expect(consoleErrorSpy).not.toHaveBeenCalledWith("Failed to auto-save session:", expect.any(Error));
    expect(deferredResolvers).toHaveLength(2);

    deferredResolvers[1]?.({
      session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
      saved_message_count: 2,
      saved_messages: [secondMessages[0], { ...secondMessages[1]!, id: buildMessageId("db-b") }],
    });
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();

    expect(params.applyCanonicalMessage).toHaveBeenCalledWith(buildMessageId("temp-b"), {
      ...secondMessages[1]!,
      id: buildMessageId("db-b"),
    });
    consoleErrorSpy.mockRestore();
  });

  it("applies saved canonical message parts and telemetry after auto-save", async () => {
    const frontendPartId = buildPartId("00000000-0000-4000-8000-000000000101");
    const savedPartId = buildPartId("00000000-0000-4000-8000-000000000202");
    const frontendAssistant = {
      ...buildMessage("temp-assistant", "root", "assistant", "answer"),
      parts: [{ type: "text" as const, text: "answer", id: frontendPartId }],
      generation_telemetry: {
        part_telemetry: {
          [savedPartId]: { source: "answer" },
        },
      },
    };
    const savedAssistant = {
      ...frontendAssistant,
      id: buildMessageId("db-assistant"),
      parts: [{ type: "text" as const, text: "answer", id: savedPartId }],
      generation_telemetry: {
        part_telemetry: {
          [savedPartId]: { source: "answer" },
        },
      },
    };
    vi.mocked(chatSessionService.saveSessionRequest).mockResolvedValueOnce({
      session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
      saved_message_count: 2,
      saved_messages: [buildMessage("root", null, "user", "root"), savedAssistant],
    });
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: [buildMessage("root", null, "user", "root"), frontendAssistant],
      activeMessageId: buildMessageId("temp-assistant"),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await Promise.resolve();
    await Promise.resolve();

    expect(params.applyCanonicalMessage).toHaveBeenCalledWith(buildMessageId("temp-assistant"), savedAssistant);
  });
});
