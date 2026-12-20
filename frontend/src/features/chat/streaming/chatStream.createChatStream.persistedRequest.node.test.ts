import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  buildByteSize,
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildSessionId,
} from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { createAssistantContinuationStream, createChatStream } from "./chatStream";

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
  continueAssistantMessageApiSessionsSessionIdMessagesMessageIdContinuePost: vi.fn(),
  sendChatMessageApiSessionsSessionIdMessagesPost: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {
    baseUrl: "http://localhost:8000",
  },
}));

import {
  chatCompletionsApiChatCompletionsPost,
  continueAssistantMessageApiSessionsSessionIdMessagesMessageIdContinuePost,
  sendChatMessageApiSessionsSessionIdMessagesPost,
} from "@/types/api/sdk.gen";

const createDoneStream = () =>
  new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
      controller.close();
    },
  });

describe("createChatStream - Persisted session and provider-only patch requests", () => {
  const mockMessages: Message[] = [
    {
      id: buildMessageId("1"),
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: new Date().toISOString(),
      isStreaming: false,
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(console, "warn").mockImplementation(() => {});
  });

  it("calls session message API with parts when sessionId is provided", async () => {
    const mockResponse = {
      data: createDoneStream(),
      request: new Request("https://example.test"),
      response: new Response(),
    };
    vi.mocked(sendChatMessageApiSessionsSessionIdMessagesPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();
    const messagesWithImage: Message[] = [
      {
        ...mockMessages[0],
        id: buildMessageId("message-1"),
        parts: [
          { type: "text", text: "Look at this" },
          {
            id: buildPartId("image-1"),
            type: "image",
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("asset-1"),
            filename: "photo.png",
            original_size_bytes: buildByteSize(1024),
            display_url: "/media/display",
            quality_hint: "auto",
          },
        ],
        parent_chat_message_id: buildMessageId("parent-1"),
        continuation_source_message_id: buildMessageId("continuation-1"),
        edited_source_message_id: buildMessageId("edited-1"),
      },
    ];

    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: { temperature: 0.8, top_p: null, max_tokens: 200 },
      messages: messagesWithImage,
      abortSignal: abortController.signal,
      sessionId: buildSessionId("session-123"),
      assistantMessageId: buildMessageId("assistant-1"),
      expectedRevision: trustedSessionRevision(7),
      chatPromptConfig: { history_message_count: 1 },
    });

    expect(sendChatMessageApiSessionsSessionIdMessagesPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      path: { session_id: buildSessionId("session-123") },
      body: {
        action_kind: "send",
        target: {
          action_kind: "send",
          user_message_id: buildMessageId("message-1"),
          parent_message_id: buildMessageId("parent-1"),
          assistant_message_id: buildMessageId("assistant-1"),
        },
        assistant_message_id: buildMessageId("assistant-1"),
        expected_revision: trustedSessionRevision(7),
        message: {
          id: buildMessageId("message-1"),
          role: "user",
          parts: [
            { type: "text", text: "Look at this" },
            {
              id: buildPartId("image-1"),
              type: "image",
              media_type: "image/png",
              media_asset_id: buildMediaAssetId("asset-1"),
              quality_hint: "auto",
            },
          ],
          parent_chat_message_id: buildMessageId("parent-1"),
          continuation_source_message_id: buildMessageId("continuation-1"),
          edited_source_message_id: buildMessageId("edited-1"),
        },
        model: "gpt-4",
        provider_request_options: null,
        chat_prompt_config: { history_message_count: 1 },
        params: {
          temperature: 0.8,
          max_tokens: 200,
        },
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
    expect(chatCompletionsApiChatCompletionsPost).not.toHaveBeenCalled();
  });

  it("sends reasoning effort and the capability snapshot through the durable request", async () => {
    const mockResponse = {
      data: createDoneStream(),
      request: new Request("https://example.test"),
      response: new Response(),
    };
    vi.mocked(sendChatMessageApiSessionsSessionIdMessagesPost).mockResolvedValue(mockResponse);

    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: { reasoning_effort: "medium" },
      capabilities: {
        image_input: "unknown",
        image_output: "unknown",
        audio_input: "unknown",
        audio_output: "unknown",
        reasoning: "supported",
      },
      messages: mockMessages,
      abortSignal: new AbortController().signal,
      sessionId: buildSessionId("session-reasoning"),
      assistantMessageId: buildMessageId("assistant-reasoning"),
      expectedRevision: trustedSessionRevision(3),
    });

    expect(sendChatMessageApiSessionsSessionIdMessagesPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          params: { reasoning_effort: "medium" },
          capabilities: expect.objectContaining({ reasoning: "supported" }),
        }),
      }),
    );
  });

  it("sends JSON Schema under params through the durable request", async () => {
    const mockResponse = {
      data: createDoneStream(),
      request: new Request("https://example.test"),
      response: new Response(),
    };
    vi.mocked(sendChatMessageApiSessionsSessionIdMessagesPost).mockResolvedValue(mockResponse);
    const responseFormat = {
      type: "json_schema",
      json_schema: {
        name: "response",
        schema: { type: "object", properties: { event_name: { type: "string" } }, required: ["event_name"] },
      },
    } as const;

    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: { response_format: responseFormat },
      messages: mockMessages,
      abortSignal: new AbortController().signal,
      sessionId: buildSessionId("session-json-schema"),
      assistantMessageId: buildMessageId("assistant-json-schema"),
      expectedRevision: trustedSessionRevision(4),
    });

    expect(sendChatMessageApiSessionsSessionIdMessagesPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({ params: { response_format: responseFormat } }),
      }),
    );
  });

  it("calls the saved-session assistant continuation API with provider-only patch data", async () => {
    const mockResponse = {
      data: createDoneStream(),
      request: new Request("https://example.test"),
      response: new Response(),
    };
    vi.mocked(continueAssistantMessageApiSessionsSessionIdMessagesMessageIdContinuePost).mockResolvedValue(
      mockResponse,
    );

    const abortController = new AbortController();

    await createAssistantContinuationStream({
      sessionId: buildSessionId("session-123"),
      sourceMessageId: buildMessageId("source-assistant"),
      sourceParentMessageId: buildMessageId("parent-user"),
      selectedModel: "gpt-4",
      chatParams: { temperature: 0.8 },
      editedContent: "Edited prefix",
      deleteSourceAfterContinue: true,
      providerRequestPatch: {
        params: { temperature: 0.8 },
        request_messages: [
          {
            role: "assistant",
            parts: [{ type: "text", text: "Edited prefix" }],
          },
        ],
        request_messages_mode: "replace",
      },
      chatPromptConfig: { history_message_count: 1 },
      abortSignal: abortController.signal,
      assistantMessageId: buildMessageId("assistant-continuation"),
      expectedRevision: trustedSessionRevision(1),
    });

    expect(continueAssistantMessageApiSessionsSessionIdMessagesMessageIdContinuePost).toHaveBeenCalledWith({
      client: expect.any(Object),
      path: { session_id: buildSessionId("session-123"), message_id: buildMessageId("source-assistant") },
      body: {
        target: {
          action_kind: "continue",
          source_assistant_message_id: buildMessageId("source-assistant"),
          parent_message_id: buildMessageId("parent-user"),
          assistant_message_id: buildMessageId("assistant-continuation"),
          delete_source: true,
          edited_content_digest: "69d01c870bb2eea6215a2e7c7e81c6ee4a80523532b1391cb49fc92ae11520a1",
        },
        assistant_message_id: buildMessageId("assistant-continuation"),
        expected_revision: trustedSessionRevision(1),
        edited_content: "Edited prefix",
        delete_source_after_continue: true,
        model: "gpt-4",
        params: { temperature: 0.8 },
        provider_request_patch: {
          params: { temperature: 0.8 },
          request_messages: [
            {
              role: "assistant",
              parts: [{ type: "text", text: "Edited prefix" }],
            },
          ],
          request_messages_mode: "replace",
        },
        chat_prompt_config: { history_message_count: 1 },
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
    expect(sendChatMessageApiSessionsSessionIdMessagesPost).not.toHaveBeenCalled();
  });
});
