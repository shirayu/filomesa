import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { StreamingError } from "@/features/chat/streaming/chatStream.errors";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildErrorId, buildMessageId } from "@/test/utils/semantic-type-builders";
import { CHAT_ERROR_CODE, EXTERNAL_API_ERROR_CODE } from "@/types/api/contracts.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";
import { toStreamOperationError } from "./useChatStreaming.errors";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

const { mockNormalizeError } = vi.hoisted(() => ({
  mockNormalizeError: vi.fn((_error: unknown, fallback: string) => ({
    source: "client" as const,
    message: fallback,
    retryable: false,
  })),
}));

vi.mock("@/features/notifications/useApiErrorHandler", () => ({
  normalizeError: mockNormalizeError,
  useApiErrorHandler: () => ({
    normalizeError: mockNormalizeError,
    handleError: vi.fn((_error: unknown, fallback: string) => fallback),
    extractErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
  }),
}));

const { createChatStream, processStreamChunk } = await import("@/features/chat/streaming/chatStream");
const { normalizeError } = await import("@/features/notifications/useApiErrorHandler");
const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

describe("toStreamOperationError provider detail projection", () => {
  it.each([
    ["", undefined],
    ["a".repeat(1000), "a".repeat(1000)],
    ["a".repeat(1001), `${"a".repeat(999)}…`],
    [" first\tsecond\nthird ", "first second third"],
  ])("projects bounded single-line detail", (detail, expected) => {
    const error = new StreamingError({
      detail,
      error_id: buildErrorId(),
      error_code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
      category: "chat",
      workflow_error_policy: null,
      timestamp: "2026-01-01T00:00:00Z",
    });
    const normalized = {
      source: "api" as const,
      code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
      message: "translated summary",
      detail,
      retryable: false,
    };

    const projected = toStreamOperationError(
      error,
      (key) => key,
      () => normalized,
    );

    expect(projected.detail).toBe(expected);
    expect(projected.message).toBe("translated summary");
  });
});

describe("toStreamOperationError context overflow diagnostics", () => {
  const project = (context: Record<string, unknown>) => {
    const error = new StreamingError({
      detail: "prompt too long",
      error_id: buildErrorId(),
      error_code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED,
      category: "chat",
      workflow_error_policy: null,
      context,
      timestamp: "2026-01-01T00:00:00Z",
    });
    return toStreamOperationError(
      error,
      (key) => key,
      () => ({ source: "api" as const, code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED, message: "m", retryable: false }),
    ).context;
  };

  it("keeps a valid prompt length and context limit pair", () => {
    expect(project({ status_code: 400, prompt_length: 5120, context_limit: 4096, request_body: "x" })).toEqual({
      status_code: 400,
      prompt_length: 5120,
      context_limit: 4096,
    });
  });

  it.each([
    ["null", null],
    ["string", "4096"],
    ["fraction", 4096.5],
    ["zero", 0],
    ["negative", -1],
  ])("drops both numbers when one is %s but keeps other valid diagnostics", (_name, invalid) => {
    const withInvalidLimit = { status_code: 400, prompt_length: 5120, context_limit: invalid };
    const withInvalidPrompt = { status_code: 400, prompt_length: invalid, context_limit: 4096 };

    expect(project(withInvalidLimit)).toEqual({ status_code: 400 });
    expect(project(withInvalidPrompt)).toEqual({ status_code: 400 });
  });
});

describe("toStreamOperationError context overflow diagnostics when a value is absent", () => {
  it.each(["prompt_length", "context_limit"])("drops the remaining number when %s is absent", (absent) => {
    const context: Record<string, unknown> = { status_code: 400, prompt_length: 5120, context_limit: 4096 };
    delete context[absent];
    const error = new StreamingError({
      detail: "prompt too long",
      error_id: buildErrorId(),
      error_code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED,
      category: "chat",
      workflow_error_policy: null,
      context,
      timestamp: "2026-01-01T00:00:00Z",
    });

    const projected = toStreamOperationError(
      error,
      (key) => key,
      () => ({ source: "api" as const, code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED, message: "m", retryable: false }),
    );

    expect(projected.context).toEqual({ status_code: 400 });
  });
});

describe("useChatStreaming – error source classification", () => {
  let mockCallbacks: StreamingCallbacks;

  beforeEach(() => {
    vi.clearAllMocks();
    mockCallbacks = {
      onContentUpdate: vi.fn(),
      onReasoningUpdate: vi.fn(),
      onInitializeStreamBuffer: vi.fn(),
      onReasoningPartIdAssigned: vi.fn(),
      onFinish: vi.fn(),
      onError: vi.fn(),
      onRemoveMessage: vi.fn(),
      setIsLoading: vi.fn(),
      setStreamingMessageId: vi.fn(),
      setRegeneratingMessageId: vi.fn(),
      setMessageOperationState: vi.fn(),
    };
  });

  it("should handle stream errors", async () => {
    const testError = new Error("Stream error");
    vi.mocked(createChatStream).mockRejectedValue(testError);

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-1", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-6"),
      requestSource: defaultRequestSource,
    });

    expect(mockCallbacks.onError).toHaveBeenCalledWith(
      expect.objectContaining({ source: "client", message: expect.any(String) }),
    );
    expect(mockCallbacks.onRemoveMessage).toHaveBeenCalledWith(buildMessageId("assistant-6"));
    expect(mockCallbacks.setIsLoading).toHaveBeenCalledWith(false);
  });

  it("finalizes validated answer content after an ordinary transport error", async () => {
    const stream = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"partial answer"}}]}\n\n';
      throw new TypeError("fetch failed");
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "partial answer" });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    const finalState = await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-partial-error", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-partial-error"),
      requestSource: defaultRequestSource,
    });

    expect(finalState).toMatchObject({
      finalContent: "partial answer",
      streamStatus: "error",
      assistantMessagePayload: {
        id: buildMessageId("assistant-partial-error"),
        text_content: "partial answer",
        parts: [{ type: "text", text: "partial answer" }],
      },
    });
    expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-partial-error"),
      expect.objectContaining({ final_content: "partial answer", final_reasoning: "" }),
    );
    expect(mockCallbacks.onRemoveMessage).not.toHaveBeenCalled();
    expect(mockCallbacks.onError).toHaveBeenCalledOnce();
  });

  it("preserves generated text when persistence conflict happens after content", async () => {
    const stream = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"partial answer"}}]}\n\n';
      throw new StreamingError({
        detail: "revision conflict",
        error_id: buildErrorId(),
        error_code: CHAT_ERROR_CODE.SESSION_REVISION_CONFLICT,
        category: "chat",
        workflow_error_policy: null,
        timestamp: "2026-01-01T00:00:00Z",
      });
    })();
    vi.mocked(normalizeError).mockReturnValueOnce({
      source: "api",
      code: CHAT_ERROR_CODE.SESSION_REVISION_CONFLICT,
      message: "revision conflict",
      retryable: false,
    });
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "partial answer" });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-2", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-conflict-after-content"),
      requestSource: defaultRequestSource,
    });

    expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(
      buildMessageId("assistant-conflict-after-content"),
      "partial answer",
    );
    expect(mockCallbacks.onRemoveMessage).not.toHaveBeenCalled();
    expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-conflict-after-content"),
      expect.objectContaining({
        final_content: "partial answer",
        final_reasoning: "",
      }),
    );
    expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-conflict-after-content"),
      expect.not.objectContaining({
        generation_result: expect.objectContaining({ finish_reason: "aborted" }),
      }),
    );
    expect(mockCallbacks.onError).toHaveBeenCalledWith(
      expect.objectContaining({ code: CHAT_ERROR_CODE.SESSION_REVISION_CONFLICT }),
    );
  });

  it("preserves api source for normalized api errors", async () => {
    const testError = { error_code: CHAT_ERROR_CODE.GENERAL, category: "application" };
    vi.mocked(createChatStream).mockRejectedValue(testError);
    const { normalizeError } = await import("@/features/notifications/useApiErrorHandler");
    vi.mocked(normalizeError).mockReturnValueOnce({
      source: "api",
      code: CHAT_ERROR_CODE.GENERAL,
      message: "api failure",
      retryable: false,
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-3", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-api-error"),
      requestSource: defaultRequestSource,
    });

    expect(mockCallbacks.onError).toHaveBeenCalledWith(
      expect.objectContaining({ source: "api", code: CHAT_ERROR_CODE.GENERAL, message: "api failure" }),
    );
  });

  it("preserves client source for generic client errors", async () => {
    const testError = new Error("Unexpected client failure");
    vi.mocked(createChatStream).mockRejectedValue(testError);
    const { normalizeError } = await import("@/features/notifications/useApiErrorHandler");
    vi.mocked(normalizeError).mockReturnValueOnce({
      source: "client",
      message: "client failure",
      retryable: false,
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-4", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-client-error"),
      requestSource: defaultRequestSource,
    });

    expect(mockCallbacks.onError).toHaveBeenCalledWith(
      expect.objectContaining({ source: "client", message: "client failure" }),
    );
  });

  it("maps fetch transport errors to stream source", async () => {
    const testError = new TypeError("Failed to fetch");
    vi.mocked(createChatStream).mockRejectedValue(testError);
    const { normalizeError } = await import("@/features/notifications/useApiErrorHandler");
    vi.mocked(normalizeError).mockReturnValueOnce({
      source: "client",
      message: "network failure",
      retryable: false,
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-5", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-network-error"),
      requestSource: defaultRequestSource,
    });

    expect(mockCallbacks.onError).toHaveBeenCalledWith(
      expect.objectContaining({ source: "stream", message: "network failure" }),
    );
  });

  it("preserves bounded provider diagnostics and drops unapproved context for notification history", async () => {
    const stream = (async function* () {
      yield "\n";
      throw new StreamingError({
        detail: "  provider\terror\nreason  ",
        error_id: buildErrorId(),
        error_code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
        category: "chat",
        workflow_error_policy: null,
        context: {
          status_code: 404,
          error_type: "not_found_error",
          provider_code: "model_not_found",
          phase: "inter_chunk",
          timeout_kind: "inter_chunk",
          timeout_seconds: 0.5,
          chunk_count: 2,
          prompt_length: 5120,
          context_limit: 4096,
          authorization: "Bearer secret",
          request_body: "private prompt",
          stack: "traceback",
        },
        timestamp: "2026-01-01T00:00:00Z",
      });
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(normalizeError).mockReturnValueOnce({
      source: "api",
      code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
      message: "translated summary",
      detail: "  provider\terror\nreason  ",
      context: { authorization: "Bearer secret" },
      retryable: false,
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-provider-diagnostic", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-provider-diagnostic"),
      requestSource: defaultRequestSource,
    });

    expect(mockCallbacks.onError).toHaveBeenCalledWith(
      expect.objectContaining({
        source: "api",
        message: "translated summary",
        detail: "provider error reason",
        context: {
          status_code: 404,
          error_type: "not_found_error",
          provider_code: "model_not_found",
          phase: "inter_chunk",
          timeout_kind: "inter_chunk",
          timeout_seconds: 0.5,
          chunk_count: 2,
          prompt_length: 5120,
          context_limit: 4096,
        },
        debug: undefined,
      }),
    );
    const reported = vi.mocked(mockCallbacks.onError).mock.calls[0]?.[0];
    expect(JSON.stringify(reported)).not.toContain("Bearer secret");
    expect(JSON.stringify(reported)).not.toContain("private prompt");
    expect(JSON.stringify(reported)).not.toContain("traceback");
  });

  it("maps Safari fetch errors (Load failed) to stream source", async () => {
    const testError = new TypeError("Load failed");
    vi.mocked(createChatStream).mockRejectedValue(testError);
    const { normalizeError } = await import("@/features/notifications/useApiErrorHandler");
    vi.mocked(normalizeError).mockReturnValueOnce({
      source: "client",
      message: "network failure",
      retryable: false,
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-6", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-safari-error"),
      requestSource: defaultRequestSource,
    });

    expect(mockCallbacks.onError).toHaveBeenCalledWith(
      expect.objectContaining({ source: "stream", message: "network failure" }),
    );
  });
});
