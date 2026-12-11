import { describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import { createUserMessage } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import type { StreamingCallbacks, StreamOptions } from "./useChatStreaming";
import {
  createStreamForExpectedRevision,
  recoverAbortedSessionRevisionValue,
} from "./useChatStreaming.revisionGateway";

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createAssistantContinuationStream: vi.fn(),
  createChatStream: vi.fn(),
}));

const { createAssistantContinuationStream, createChatStream } = await import("@/features/chat/streaming/chatStream");

const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

const createOptions = (overrides: Partial<StreamOptions> = {}): StreamOptions => ({
  selectedModel: trustedWireModelId("test-model"),
  chatParams: { temperature: 0.7 },
  requestMessages: [],
  requestBuilder: { historyMessages: [], latestMessage: createUserMessage("hello") },
  assistantMessageId: buildMessageId("assistant-recovery-value"),
  requestSource: defaultRequestSource,
  sessionId: buildSessionId("session-1"),
  ...overrides,
});

describe("useChatStreaming revision gateway", () => {
  it("requires an expected revision before opening a persisted stream", async () => {
    await expect(
      createStreamForExpectedRevision({
        options: createOptions({ assistantMessageId: buildMessageId("assistant-revision-required") }),
        selectedModel: trustedWireModelId("test-model"),
        effectiveChatParams: { temperature: 0.7 },
        effectiveChatPromptConfig: null,
        effectiveRequestMessages: [],
        requestMessagesMode: "unchanged",
        requestMessagesMutationStartIndex: null,
        automationRequestMessagesDelta: [],
        assistantMessageId: buildMessageId("assistant-revision-required"),
        abortSignal: new AbortController().signal,
      }),
    ).rejects.toThrow("Expected revision is required for persisted stream");
    expect(createChatStream).not.toHaveBeenCalled();
  });

  it("does not open a continuation stream when a patch message has only blank content", async () => {
    const sourceMessage = createUserMessage("source");
    const blankMessage = createUserMessage(" \t\n");

    await expect(
      createStreamForExpectedRevision({
        options: createOptions({ requestMessages: [sourceMessage] }),
        selectedModel: trustedWireModelId("test-model"),
        effectiveChatParams: { temperature: 0.7 },
        effectiveChatPromptConfig: null,
        effectiveRequestMessages: [blankMessage],
        requestMessagesMode: "replace",
        requestMessagesMutationStartIndex: 0,
        automationRequestMessagesDelta: [blankMessage],
        assistantMessageId: buildMessageId("assistant-empty-patch"),
        continuationSourceMessageId: sourceMessage.id,
        abortSignal: new AbortController().signal,
        expectedRevision: buildSessionRevision(1),
      }),
    ).rejects.toThrow("Message content must include non-empty");

    expect(createAssistantContinuationStream).not.toHaveBeenCalled();
  });

  it("does not open a sessionless stream for an empty request-message mutation", async () => {
    await expect(
      createStreamForExpectedRevision({
        options: createOptions({ sessionId: undefined }),
        selectedModel: trustedWireModelId("test-model"),
        effectiveChatParams: { temperature: 0.7 },
        effectiveChatPromptConfig: null,
        effectiveRequestMessages: [],
        requestMessagesMode: "replace",
        requestMessagesMutationStartIndex: 0,
        automationRequestMessagesDelta: [],
        assistantMessageId: buildMessageId("assistant-empty-sessionless-mutation"),
        abortSignal: new AbortController().signal,
      }),
    ).rejects.toThrow("must include messages");

    expect(createChatStream).not.toHaveBeenCalled();
  });

  it("does not open a continuation stream for an empty request-message mutation", async () => {
    const sourceMessage = createUserMessage("source");

    await expect(
      createStreamForExpectedRevision({
        options: createOptions({ requestMessages: [sourceMessage] }),
        selectedModel: trustedWireModelId("test-model"),
        effectiveChatParams: { temperature: 0.7 },
        effectiveChatPromptConfig: null,
        effectiveRequestMessages: [],
        requestMessagesMode: "replace",
        requestMessagesMutationStartIndex: 0,
        automationRequestMessagesDelta: [],
        assistantMessageId: buildMessageId("assistant-empty-continuation-mutation"),
        continuationSourceMessageId: sourceMessage.id,
        abortSignal: new AbortController().signal,
        expectedRevision: buildSessionRevision(1),
      }),
    ).rejects.toThrow("must include messages");

    expect(createAssistantContinuationStream).not.toHaveBeenCalled();
  });

  it("fails closed for persisted non-continuation sends when a workflow mutated request messages", async () => {
    await expect(
      createStreamForExpectedRevision({
        options: createOptions(),
        selectedModel: trustedWireModelId("test-model"),
        effectiveChatParams: { temperature: 0.7 },
        effectiveChatPromptConfig: null,
        effectiveRequestMessages: [createUserMessage("hello")],
        requestMessagesMode: "append",
        requestMessagesMutationStartIndex: 0,
        automationRequestMessagesDelta: [createUserMessage("workflow addition")],
        assistantMessageId: buildMessageId("assistant-persisted-append"),
        abortSignal: new AbortController().signal,
        expectedRevision: buildSessionRevision(1),
      }),
    ).rejects.toThrow("not supported for persisted non-continuation sends");
    expect(createChatStream).not.toHaveBeenCalled();
    expect(createAssistantContinuationStream).not.toHaveBeenCalled();
  });

  it("allows persisted non-continuation sends when the request-message mode is unchanged", async () => {
    vi.mocked(createChatStream).mockResolvedValue((async function* () {})());

    await createStreamForExpectedRevision({
      options: createOptions(),
      selectedModel: trustedWireModelId("test-model"),
      effectiveChatParams: { temperature: 0.7 },
      effectiveChatPromptConfig: null,
      effectiveRequestMessages: [createUserMessage("hello")],
      requestMessagesMode: "unchanged",
      requestMessagesMutationStartIndex: null,
      automationRequestMessagesDelta: [],
      assistantMessageId: buildMessageId("assistant-persisted-unchanged"),
      abortSignal: new AbortController().signal,
      expectedRevision: buildSessionRevision(1),
    });

    expect(createChatStream).toHaveBeenCalled();
  });

  it("sends the raw current message and effective prompt config for saved chats", async () => {
    vi.mocked(createChatStream).mockResolvedValue((async function* () {})());
    const rawCurrent = createUserMessage("raw current content");
    const transformedCurrent = createUserMessage("[raw current content]");
    const chatPromptConfig = { history_message_count: 2 };

    await createStreamForExpectedRevision({
      options: createOptions({ requestBuilder: { historyMessages: [], latestMessage: rawCurrent } }),
      selectedModel: trustedWireModelId("test-model"),
      effectiveChatParams: { temperature: 0.7 },
      effectiveChatPromptConfig: chatPromptConfig,
      effectiveRequestMessages: [transformedCurrent],
      requestMessagesMode: "unchanged",
      requestMessagesMutationStartIndex: null,
      automationRequestMessagesDelta: [],
      assistantMessageId: buildMessageId("assistant-raw-current"),
      abortSignal: new AbortController().signal,
      expectedRevision: buildSessionRevision(1),
    });

    expect(createChatStream).toHaveBeenCalledWith(
      expect.objectContaining({ messages: [rawCurrent], chatPromptConfig }),
    );
  });

  it("returns recovered abort revision values only for commit-partial aborts with local partials", async () => {
    const recoverSessionRevision = vi.fn().mockResolvedValue(9);
    const callbacks: StreamingCallbacks = {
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
      recoverSessionRevision,
    };
    const options = createOptions();

    await expect(
      recoverAbortedSessionRevisionValue({
        options,
        callbacks,
        streamStatus: "aborted",
        partialContent: "",
        partialReasoning: "reasoning",
      }),
    ).resolves.toBe(9);
    await expect(
      recoverAbortedSessionRevisionValue({
        options: createOptions({ abortPolicy: "discard-partial" }),
        callbacks,
        streamStatus: "aborted",
        partialContent: "content",
        partialReasoning: "",
      }),
    ).resolves.toBe(false);
    await expect(
      recoverAbortedSessionRevisionValue({
        options,
        callbacks,
        streamStatus: "finished",
        partialContent: "content",
        partialReasoning: "",
      }),
    ).resolves.toBe(false);
    await expect(
      recoverAbortedSessionRevisionValue({
        options,
        callbacks,
        streamStatus: "aborted",
        partialContent: "",
        partialReasoning: "",
      }),
    ).resolves.toBe(false);

    expect(recoverSessionRevision).toHaveBeenCalledTimes(1);
    expect(recoverSessionRevision).toHaveBeenCalledWith(buildSessionId("session-1"));
  });
});
