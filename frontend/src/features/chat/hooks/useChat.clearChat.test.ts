import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ChatParams } from "@/types/chat";
import { useChatFacade } from "./useChatFacade";

// Mock react-i18next
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// Mock useApiErrorHandler
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: (error: unknown, defaultMessage: string): string => {
      if (error instanceof Error) {
        return error.message;
      }
      if (typeof error === "string") {
        return error;
      }
      return defaultMessage;
    },
  }),
  normalizeError: (error: unknown, defaultMessage: string) => ({
    source: "client" as const,
    message: error instanceof Error ? error.message : defaultMessage,
    retryable: false,
    cause: error,
  }),
}));

// Mock the chatStream service
vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

// Mock the chatSessionService
vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
    stopStream: vi.fn(),
  },
}));

import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";
import { trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";

describe("useChatFacade - clearChat", () => {
  const mockChatParams: ChatParams = {
    temperature: 0.7,
    max_tokens: 100,
  };

  const testQueryClient = new QueryClient();
  const defaultProps = {
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    chatParams: mockChatParams,
    chatPromptConfig: null,
    onSessionGone: vi.fn(),
    queryClient: testQueryClient,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    // Suppress console errors during tests
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("should clear all messages and reset state", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    // Add some messages first
    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: "Hello" } }] };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({
      content: "Hello",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    await act(async () => {
      await result.current.sendMessage("Test message");
    });

    expect(result.current.messages).toHaveLength(2);

    // Clear chat
    act(() => {
      result.current.clearChat();
    });

    expect(result.current.messages).toHaveLength(0);
    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);
    expect(result.current.error).toBe(null);
  });

  it("should abort ongoing request when clearing chat", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    const createMockAsyncGenerator = () =>
      (async function* () {
        // Long delay to simulate ongoing request
        await new Promise((resolve) => setTimeout(resolve, 100));
        yield { choices: [{ delta: { content: "Hello" } }] };
      })();

    vi.mocked(createChatStream).mockImplementation(() => {
      return Promise.resolve(createMockAsyncGenerator());
    });

    // Start request
    act(() => {
      result.current.sendMessage("Test message");
    });

    // Clear chat while request is ongoing
    act(() => {
      result.current.clearChat();
    });

    expect(result.current.messages).toHaveLength(0);
  });
});
