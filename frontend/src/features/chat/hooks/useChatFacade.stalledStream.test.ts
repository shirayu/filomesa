import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { createStalledStreamGenerator } from "@/features/chat/test-utils";
import type { ChatParams } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useChatFacade } from "./useChatFacade";
import { STREAM_IDLE_TIMEOUT_MS } from "./useChatStreaming.loop";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: (error: unknown, defaultMessage: string): string => {
      if (error instanceof Error) return error.message;
      if (typeof error === "string") return error;
      return defaultMessage;
    },
    extractErrorMessage: (error: unknown, defaultMessage: string): string => {
      if (error instanceof Error) return error.message;
      if (typeof error === "string") return error;
      return defaultMessage;
    },
  }),
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
  },
}));

import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";

describe("useChatFacade - stalled stream reproduction", () => {
  const chatParams: ChatParams = {
    temperature: 0.7,
    max_tokens: 100,
  };
  const testQueryClient = new QueryClient();

  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("clears loading state after a stalled stream timeout and allows another send", async () => {
    vi.mocked(createChatStream)
      .mockResolvedValueOnce(createStalledStreamGenerator())
      .mockResolvedValueOnce(
        (async function* () {
          yield { choices: [{ delta: { content: "second response" } }] };
        })(),
      );
    vi.mocked(processStreamChunk).mockReturnValue({ content: "partial" });

    const { result } = renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("test-model"),
        chatParams,
        chatPromptConfig: null,
        onSessionGone: vi.fn(),
        queryClient: testQueryClient,
      }),
    );

    let settled = false;
    const sendPromise = result.current.sendMessage("first").finally(() => {
      settled = true;
    });

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
      await Promise.resolve();
    });

    expect(result.current.messages).toHaveLength(2);
    expect(extractDisplayText(result.current.messages[1])).toBe("partial");

    expect(settled).toBe(false);
    expect(result.current.isLoading).toBe(true);
    expect(result.current.streamingMessageId).toBe(result.current.messages[1].id);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(STREAM_IDLE_TIMEOUT_MS);
      await sendPromise;
    });

    expect(settled).toBe(true);
    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);

    vi.mocked(processStreamChunk).mockReturnValue({ content: "second response" });

    await act(async () => {
      await result.current.sendMessage("second");
    });

    expect(result.current.messages).toHaveLength(4);
    expect(extractDisplayText(result.current.messages[0])).toBe("first");
    expect(extractDisplayText(result.current.messages[1])).toBe("partial");
    expect(extractDisplayText(result.current.messages[2])).toBe("second");
    expect(extractDisplayText(result.current.messages[3])).toBe("second response");
  });
});
