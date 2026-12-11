import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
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
    extractErrorMessage: (error: unknown, defaultMessage: string): string => {
      if (error instanceof Error) {
        return error.message;
      }
      if (typeof error === "string") {
        return error;
      }
      return defaultMessage;
    },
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
  },
}));

import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";
import { trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";

describe("useChatFacade - AbortController behavior", () => {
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

  it("should handle chunk processing errors gracefully", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: "Hello" } }] };
      yield { invalid: "chunk" }; // This will cause processStreamChunk to fail
      yield { choices: [{ delta: { content: "World" } }] };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "Hello" })
      .mockImplementationOnce(() => {
        throw new Error("Parse error");
      })
      .mockReturnValueOnce({
        content: "World",
        generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
      });

    await act(async () => {
      await result.current.sendMessage("Test message");
    });

    // Should still work despite chunk processing error
    expect(result.current.messages).toHaveLength(2);
    expect(extractDisplayText(result.current.messages[1])).toBe("HelloWorld");
    expect(result.current.isLoading).toBe(false);
  });

  it("should cleanup AbortController on unmount", async () => {
    const { result, unmount } = renderHook(() => useChatFacade(defaultProps));

    let capturedAbortSignal: AbortSignal | undefined;

    vi.mocked(createChatStream).mockImplementation((params) => {
      capturedAbortSignal = params.abortSignal;
      return new Promise(() => {
        // Intentionally pending to keep request in-flight until unmount.
      });
    });

    // Start a request
    await act(async () => {
      void result.current.sendMessage("Test message");
      await Promise.resolve();
    });

    expect(capturedAbortSignal).toBeDefined();
    expect(capturedAbortSignal?.aborted).toBe(false);

    // Unmount the component
    unmount();

    // AbortSignal should be aborted by useEffect cleanup
    expect(capturedAbortSignal?.aborted).toBe(true);
  });

  it("should handle aborted stream iteration", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    const createMockAsyncGenerator = () =>
      (async function* () {
        yield { choices: [{ delta: { content: "Hello" } }] };
        // Simulate abort during iteration
        yield { choices: [{ delta: { content: "World" } }] };
      })();

    let mockAbortController: AbortController;

    vi.mocked(createChatStream).mockImplementation(() => {
      mockAbortController = new AbortController();
      return Promise.resolve(createMockAsyncGenerator());
    });

    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "Hello" })
      .mockImplementationOnce(() => {
        // Simulate abort during second chunk
        mockAbortController.abort();
        return { content: "World", generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } } };
      });

    await act(async () => {
      await result.current.sendMessage("Test message");
    });

    // Should stop processing when aborted (but content processed before abort is kept)
    expect(result.current.messages).toHaveLength(2);
    expect(extractDisplayText(result.current.messages[1])).toBe("HelloWorld");
  });
});
