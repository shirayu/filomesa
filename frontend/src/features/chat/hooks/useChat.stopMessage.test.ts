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

describe("useChatFacade - stopMessage", () => {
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

  it("should stop ongoing chat request", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    const createMockAsyncGenerator = () =>
      (async function* () {
        yield { choices: [{ delta: { content: "Hello" } }] };
        // Simulate delay to allow stop
        await new Promise((resolve) => setTimeout(resolve, 100));
        yield { choices: [{ delta: { content: "World" } }] };
      })();

    vi.mocked(createChatStream).mockImplementation(() => {
      return Promise.resolve(createMockAsyncGenerator());
    });

    vi.mocked(processStreamChunk).mockReturnValue({
      content: "Hello",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    // Start request
    act(() => {
      result.current.sendMessage("Test message");
    });

    expect(result.current.isLoading).toBe(true);

    // Stop the request
    act(() => {
      result.current.stopMessage();
    });

    // Wait a bit for the async operations to complete
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });

    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);
  });

  it("should keep stopped assistant partial with aborted finish reason", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));
    let firstChunkProcessed!: () => void;
    const firstChunk = new Promise<void>((resolve) => {
      firstChunkProcessed = resolve;
    });
    let capturedAbortSignal: AbortSignal | null = null;

    vi.mocked(createChatStream).mockImplementation(({ abortSignal }: { abortSignal: AbortSignal }) => {
      capturedAbortSignal = abortSignal;
      return Promise.resolve(
        (async function* () {
          yield { choices: [{ delta: { content: "partial" } }] };
          await new Promise<never>((_, reject) => {
            capturedAbortSignal?.addEventListener("abort", () => {
              reject(new DOMException("The user aborted a request.", "AbortError"));
            });
          });
        })(),
      );
    });

    vi.mocked(processStreamChunk).mockImplementationOnce(() => {
      firstChunkProcessed();
      return { content: "partial" };
    });

    act(() => {
      void result.current.sendMessage("Test message");
    });

    await firstChunk;

    act(() => {
      result.current.stopMessage();
    });

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    const assistant = result.current.messages.find((message) => message.role === "assistant");
    expect(assistant ? extractDisplayText(assistant) : undefined).toBe("partial");
    expect(assistant?.generation_result?.finish_reason).toBe("aborted");
    expect(
      result.current.allMessages.find((message) => message.id === assistant?.id)?.generation_result?.finish_reason,
    ).toBe("aborted");
  });

  it("keeps the received partial of a temp-mode assistant continuation after Stop", async () => {
    // Regression: continuing an assistant message in a temp (unsaved) chat always
    // passes abortPolicy "discard-partial" to executeStream. Stopping mid-continuation
    // used to remove the temporary continuation message entirely, snapping the active
    // branch back to the original (pre-continue) source text and losing the partial
    // that had already streamed to screen.
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, isTempMode: true }));

    // First, send a message and let it finish so there is a settled source assistant message.
    vi.mocked(createChatStream).mockImplementationOnce(() =>
      Promise.resolve(
        (async function* () {
          yield { choices: [{ delta: { content: "source answer" } }] };
        })(),
      ),
    );
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "source answer" });

    await act(async () => {
      await result.current.sendMessage("Question");
    });

    const sourceMessage = result.current.messages.find((message) => message.role === "assistant");
    expect(sourceMessage).toBeDefined();
    if (!sourceMessage) throw new Error("expected a source assistant message");

    // Now continue that assistant message and stop mid-stream, after a partial has arrived.
    let capturedAbortSignal: AbortSignal | null = null;
    let firstChunkProcessed!: () => void;
    const firstChunk = new Promise<void>((resolve) => {
      firstChunkProcessed = resolve;
    });
    vi.mocked(createChatStream).mockImplementationOnce(({ abortSignal }: { abortSignal: AbortSignal }) => {
      capturedAbortSignal = abortSignal;
      return Promise.resolve(
        (async function* () {
          yield { choices: [{ delta: { content: " continued" } }] };
          await new Promise<never>((_, reject) => {
            capturedAbortSignal?.addEventListener("abort", () => {
              reject(new DOMException("The user aborted a request.", "AbortError"));
            });
          });
        })(),
      );
    });
    vi.mocked(processStreamChunk).mockImplementationOnce(() => {
      firstChunkProcessed();
      return { content: " continued" };
    });

    act(() => {
      void result.current.continueAssistantMessage({
        messageId: sourceMessage.id,
        signal: new AbortController().signal,
      });
    });

    await firstChunk;

    act(() => {
      result.current.stopMessage();
    });

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    const assistantMessages = result.current.messages.filter((message) => message.role === "assistant");
    const continuation = assistantMessages.find((message) => message.id !== sourceMessage.id);
    expect(continuation).toBeDefined();
    expect(continuation ? extractDisplayText(continuation) : undefined).toBe("source answer continued");
  });

  it("should do nothing when no request is ongoing", () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    expect(result.current.isLoading).toBe(false);

    // Should not throw error
    act(() => {
      result.current.stopMessage();
    });

    expect(result.current.isLoading).toBe(false);
    expect(result.current.messages).toHaveLength(0);
  });
});
