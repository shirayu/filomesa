import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { buildMediaAssetId, buildMessageId, buildPartId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { useChatPageEffects } from "./useChatPageEffects";

const callRetry = (retry: (() => void) | null): void => {
  if (retry === null) throw new Error("dirty save retry is missing");
  retry();
};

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
    saveSessionRequest: vi.fn(),
  },
}));

const flushPromises = async () => {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
};

describe("useChatPageEffects - auto-save recovery", () => {
  let consoleErrorSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    setupDomEffectTestEnv();
    consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    consoleErrorSpy.mockRestore();
    teardownDomEffectTestEnv();
  });

  it.each([
    ["422", Object.assign(new Error("validation failed"), { status: 422 })],
    ["network error", new Error("network error")],
  ])("recovers dirty save canonical active state and cache after a newer successful %s save", async (_label, error) => {
    const staleAssistant = {
      ...buildMessage("temp-assistant", "root", "assistant", "stale answer"),
      parts: [{ type: "text" as const, text: "stale answer", id: buildPartId("stale-part") }],
      generation_telemetry: {
        part_telemetry: {
          [buildPartId("missing-part")]: { source: "stale" },
        },
      },
    };
    const retryAssistant = {
      ...staleAssistant,
      parts: [{ type: "text" as const, text: "retry answer", id: buildPartId("stale-part") }],
    };
    const savedAssistant = {
      ...retryAssistant,
      id: buildMessageId("db-assistant"),
      parts: [{ type: "text" as const, text: "retry answer", id: buildPartId("db-part") }],
      generation_telemetry: {
        part_telemetry: {
          [buildPartId("db-part")]: { source: "answer" },
        },
      },
    };
    vi.mocked(chatSessionService.saveSessionRequest)
      .mockRejectedValueOnce(error)
      .mockResolvedValueOnce({
        session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
        saved_message_count: 2,
        saved_messages: [buildMessage("root", null, "user", "root"), savedAssistant],
      });
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: [buildMessage("root", null, "user", "root"), staleAssistant],
      activeMessageId: buildMessageId("temp-assistant"),
    });
    params.queryClient.setQueryData(
      CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      buildChatHistoryResponse(buildSessionResponse(buildSessionId("session-1"), { title: null }), []),
    );
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await flushPromises();

    expect(params.saveStatusController.markError).toHaveBeenCalled();
    expect(params.onAutoSaveError).toHaveBeenCalledWith(error);
    expect(params.applyCanonicalMessage).not.toHaveBeenCalled();

    rerender({
      ...params,
      isLoading: true,
      generationFinalizedVersion: 1,
      allMessages: [params.allMessages[0]!, retryAssistant],
    });
    rerender({
      ...params,
      isLoading: false,
      generationFinalizedVersion: 2,
      allMessages: [params.allMessages[0]!, retryAssistant],
      activeMessageId: buildMessageId("temp-assistant"),
    });
    await flushPromises();

    expect(chatSessionService.saveSessionRequest).toHaveBeenCalledTimes(2);
    expect(params.applyCanonicalMessage).toHaveBeenCalledWith(buildMessageId("temp-assistant"), savedAssistant);
    expect(params.queryClient.setQueryData).toHaveBeenCalledWith(
      CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      expect.objectContaining({
        export_info: expect.objectContaining({
          format_version: "3.0",
          exported_at: expect.any(String),
        }),
        session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
        runtime_history: expect.objectContaining({
          messages: [buildMessage("root", null, "user", "root"), savedAssistant],
        }),
        workflow_execution_history: { entries: [], next_cursor: null },
      }),
    );
    expect(params.saveStatusController.markSaved).toHaveBeenCalled();
  });

  it("preserves dirty save local state when session history is reloaded after auto-save failure", async () => {
    const staleMessages = [
      buildMessage("root", null, "user", "root"),
      buildMessage("temp-assistant", "root", "assistant", "stale answer"),
    ];
    const canonicalMessages = [
      buildMessage("root", null, "user", "root"),
      {
        ...buildMessage("db-assistant", "root", "assistant", "canonical answer"),
        parts: [{ type: "text" as const, text: "canonical answer", id: buildPartId("db-part") }],
      },
    ];
    vi.mocked(chatSessionService.saveSessionRequest).mockRejectedValueOnce(new Error("network error"));
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      historyData: undefined,
      allMessages: staleMessages,
      activeMessageId: buildMessageId("temp-assistant"),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await flushPromises();

    expect(params.dirtySaveBoundaryKeyRef?.current).toBe(CHAT_BOUNDARY_KEYS.new);
    rerender({
      ...params,
      isLoading: false,
      historyData: buildChatHistoryResponse(
        buildSessionResponse(buildSessionId("session-1"), { title: null }),
        canonicalMessages,
      ),
    });
    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).not.toHaveBeenCalledWith(canonicalMessages);
    expect(params.applyCanonicalMessage).not.toHaveBeenCalled();
  });

  it("manual retry sends the same dirty save snapshot and clears the error UI after success", async () => {
    let retryDirtySave: (() => void) | null = null;
    vi.mocked(chatSessionService.saveSessionRequest)
      .mockRejectedValueOnce(new Error("network error"))
      .mockResolvedValueOnce({
        session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
        saved_message_count: 2,
        saved_messages: [
          buildMessage("root", null, "user", "root"),
          buildMessage("db-assistant", "root", "assistant", "unsaved answer"),
        ],
      });
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: [
        buildMessage("root", null, "user", "root"),
        buildMessage("temp-assistant", "root", "assistant", "unsaved answer"),
      ],
      activeMessageId: buildMessageId("temp-assistant"),
      registerDirtySaveRetry: (retry) => {
        retryDirtySave = retry;
      },
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await flushPromises();

    const firstRequest = vi.mocked(chatSessionService.saveSessionRequest).mock.calls[0]?.[0];
    expect(params.saveStatusController.markError).toHaveBeenCalled();
    expect(params.onAutoSaveError).toHaveBeenCalledWith(expect.any(Error));
    expect(retryDirtySave).toBeTypeOf("function");

    callRetry(retryDirtySave);
    await flushPromises();

    expect(chatSessionService.saveSessionRequest).toHaveBeenNthCalledWith(2, firstRequest);
    expect(params.applyCanonicalMessage).toHaveBeenCalledWith(
      buildMessageId("temp-assistant"),
      buildMessage("db-assistant", "root", "assistant", "unsaved answer"),
    );
    expect(params.saveStatusController.markSaved).toHaveBeenCalled();
    expect(params.dirtySaveBoundaryKeyRef?.current).toBeNull();
  });

  it("manual retry preserves uploaded attachment snapshot after save failure", async () => {
    let retryDirtySave: (() => void) | null = null;
    const mediaAssetId = buildMediaAssetId("11111111-1111-4111-8111-111111111111");
    const imagePartId = buildPartId("22222222-2222-4222-8222-222222222222");
    const userMessage = {
      ...buildMessage("root", null, "user", "image prompt"),
      parts: [
        { type: "text" as const, text: "image prompt" },
        {
          id: imagePartId,
          type: "image" as const,
          media_type: "image/png",
          media_asset_id: mediaAssetId,
          display_url: "/media/display",
          full_url: "/media/full",
          download_url: "/media/download",
        },
      ],
    };
    vi.mocked(chatSessionService.saveSessionRequest)
      .mockRejectedValueOnce(new Error("network error"))
      .mockResolvedValueOnce({
        session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
        saved_message_count: 1,
        saved_messages: [userMessage],
      });
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: [userMessage],
      activeMessageId: buildMessageId("root"),
      registerDirtySaveRetry: (retry) => {
        retryDirtySave = retry;
      },
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await flushPromises();

    const dirtyRequest = vi.mocked(chatSessionService.saveSessionRequest).mock.calls[0]?.[0];
    expect(dirtyRequest.messages[0]?.parts).toEqual([
      { type: "text", text: "image prompt" },
      {
        id: imagePartId,
        type: "image",
        media_type: "image/png",
        media_asset_id: mediaAssetId,
      },
    ]);
    expect(params.saveStatusController.markError).toHaveBeenCalled();

    callRetry(retryDirtySave);
    await flushPromises();

    expect(chatSessionService.saveSessionRequest).toHaveBeenNthCalledWith(2, dirtyRequest);
    expect(params.saveStatusController.markSaved).toHaveBeenCalled();
  });

  it("online retry runs once for the latest offline dirty save job", async () => {
    vi.stubGlobal("navigator", { onLine: false });
    vi.mocked(chatSessionService.saveSessionRequest)
      .mockRejectedValueOnce(new Error("offline"))
      .mockResolvedValueOnce({
        session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
        saved_message_count: 2,
        saved_messages: [
          buildMessage("root", null, "user", "root"),
          buildMessage("db-assistant", "root", "assistant", "saved answer"),
        ],
      });
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: [
        buildMessage("root", null, "user", "root"),
        buildMessage("temp-assistant", "root", "assistant", "unsaved answer"),
      ],
      activeMessageId: buildMessageId("temp-assistant"),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await flushPromises();

    expect(params.saveStatusController.markOffline).toHaveBeenCalled();

    vi.stubGlobal("navigator", { onLine: true });
    window.dispatchEvent(new Event("online"));
    window.dispatchEvent(new Event("online"));
    await flushPromises();

    expect(chatSessionService.saveSessionRequest).toHaveBeenCalledTimes(2);
    expect(params.saveStatusController.markSaved).toHaveBeenCalled();
  });
});
