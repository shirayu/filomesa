import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { ModelLeaseUnavailableError } from "@/hooks/resources/useModelOperationLease";
import { buildMessageId, buildPartId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useExecuteAssistantStream } from "./useChatFacade.executeAssistantStream";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";
import type { StreamFinalState } from "./useChatStreaming.automation";
import { executeStreamWithErrorHandling } from "./useChatStreaming.streamExecution";

vi.mock("./useChatStreaming.streamExecution", () => ({
  executeStreamWithErrorHandling: vi.fn(),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: vi.fn((_error: unknown, fallback: string) => fallback),
    extractErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
  }),
}));

const assistantMessageId = buildMessageId("assistant-external-signal");
const reasoningPartId = buildPartId("reasoning-external-signal");
const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;
const abortedState: StreamFinalState = {
  finalContent: "",
  finalReasoning: "",
  streamStatus: "aborted",
  streamErrorMessage: null,
  assistantMessagePayload: null,
};

const createCallbacks = (): StreamingCallbacks => ({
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
});

const liveCallbackCalls = (callbacks: StreamingCallbacks) =>
  [
    callbacks.onContentUpdate,
    callbacks.onReasoningUpdate,
    callbacks.onReasoningPartIdAssigned,
    callbacks.onError,
    callbacks.onRemoveMessage,
  ].map((callback) => vi.mocked(callback).mock.calls.length);

describe("useChatStreaming - external AbortSignal live callbacks", () => {
  let callbacks: StreamingCallbacks;

  beforeEach(() => {
    vi.clearAllMocks();
    callbacks = createCallbacks();
  });

  it("continues chat without lease protection when lease acquisition fails", async () => {
    vi.mocked(executeStreamWithErrorHandling).mockResolvedValue({
      accumulatedData: {},
      finalState: abortedState,
    });
    const modelId = trustedWireModelId("test-model");
    const { result } = renderHook(() => {
      const streaming = useChatStreaming(callbacks);
      return useExecuteAssistantStream({
        streaming,
        setError: vi.fn(),
        currentSessionId: undefined,
        selectedModel: modelId,
        chatParams: { temperature: 0.7 },
        runWithModelLease: async () => {
          throw new ModelLeaseUnavailableError(modelId);
        },
      });
    });

    await result.current([], assistantMessageId, null, undefined, null, defaultRequestSource, {
      historyMessages: [],
      latestMessage: createTestMessage({ id: "req-unprotected", role: "user", text: "test" }),
    });

    expect(executeStreamWithErrorHandling).toHaveBeenCalledTimes(1);
  });

  it("forwards live callbacks while the external signal is active and suppresses late ones after abort", async () => {
    const externalAbort = new AbortController();
    let deliverLiveCallbacks!: (guarded: StreamingCallbacks) => void;
    let finishStream!: () => void;
    const guardedCallbacksReady = new Promise<StreamingCallbacks>((resolve) => {
      deliverLiveCallbacks = resolve;
    });
    const streamFinished = new Promise<void>((resolve) => {
      finishStream = resolve;
    });
    vi.mocked(executeStreamWithErrorHandling).mockImplementation(async ({ callbacks: guarded }) => {
      deliverLiveCallbacks(guarded);
      await streamFinished;
      return { accumulatedData: {}, finalState: abortedState };
    });

    const { result } = renderHook(() => {
      const streaming = useChatStreaming(callbacks);
      const executeAssistantStream = useExecuteAssistantStream({
        streaming,
        setError: vi.fn(),
        currentSessionId: undefined,
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
      });
      return { executeAssistantStream };
    });
    const streamPromise = result.current.executeAssistantStream(
      [],
      assistantMessageId,
      null,
      undefined,
      null,
      defaultRequestSource,
      {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-external-signal", role: "user", text: "test" }),
      },
      externalAbort.signal,
      undefined,
      "discard-partial",
    );
    const guarded = await guardedCallbacksReady;
    expect(executeStreamWithErrorHandling).toHaveBeenCalledWith(
      expect.objectContaining({
        options: expect.objectContaining({ signal: externalAbort.signal, abortPolicy: "discard-partial" }),
      }),
    );
    const error = { source: "client" as const, message: "late failure", retryable: false };

    guarded.onContentUpdate(assistantMessageId, "active content");
    guarded.onReasoningUpdate(assistantMessageId, "active reasoning");
    guarded.onReasoningPartIdAssigned(assistantMessageId, reasoningPartId);
    guarded.onError(error);
    guarded.onRemoveMessage(assistantMessageId);

    expect(callbacks.onContentUpdate).toHaveBeenCalledWith(assistantMessageId, "active content");
    expect(callbacks.onReasoningUpdate).toHaveBeenCalledWith(assistantMessageId, "active reasoning");
    expect(callbacks.onReasoningPartIdAssigned).toHaveBeenCalledWith(assistantMessageId, reasoningPartId);
    expect(callbacks.onError).toHaveBeenCalledWith(error);
    expect(callbacks.onRemoveMessage).toHaveBeenCalledWith(assistantMessageId);
    const callsBeforeAbort = liveCallbackCalls(callbacks);
    expect(callsBeforeAbort).toEqual([1, 1, 1, 1, 1]);

    externalAbort.abort();
    guarded.onContentUpdate(assistantMessageId, "late content");
    guarded.onReasoningUpdate(assistantMessageId, "late reasoning");
    guarded.onReasoningPartIdAssigned(assistantMessageId, reasoningPartId);
    guarded.onError(error);
    guarded.onRemoveMessage(assistantMessageId);

    expect(liveCallbackCalls(callbacks)).toEqual(callsBeforeAbort);

    finishStream();
    await streamPromise;
  });
});
