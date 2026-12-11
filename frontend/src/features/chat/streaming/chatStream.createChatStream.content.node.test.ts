import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildTextAttachmentFilename,
} from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { createChatStream } from "./chatStream";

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

import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";

const createDoneStream = () =>
  new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
      controller.close();
    },
  });

describe("createChatStream - Content parts", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(console, "warn").mockImplementation(() => {});
  });

  it("includes image parts in content when sessionId is not provided and multimodal content exists", async () => {
    const mockResponse = {
      data: createDoneStream(),
      request: new Request("https://example.test"),
      response: new Response(),
    };

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();
    const mockMultimodalMessages: Message[] = [
      {
        id: buildMessageId("1"),
        role: "user",
        parts: [
          { type: "text", text: "Look at this image" },
          {
            id: buildPartId("part-1"),
            type: "image",
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("upload-123"),
            quality_hint: "auto",
          },
        ],
        session_id: null,
        user_id: null,
        parent_chat_message_id: null,
        created_at: new Date().toISOString(),
        isStreaming: false,
      },
    ];

    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: { temperature: 0.8 },
      messages: mockMultimodalMessages,
      abortSignal: abortController.signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: {
        model: "gpt-4",
        messages: [
          {
            role: "user",
            content: [
              { type: "text", text: "Look at this image" },
              {
                type: "image_url",
                image_url: {
                  url: buildMediaAssetId("upload-123"),
                },
              },
            ],
          },
        ],
        stream: true,
        temperature: 0.8,
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
  });

  it("includes input_audio parts in content when sessionId is not provided and the first turn has no session yet", async () => {
    const mockResponse = {
      data: createDoneStream(),
      request: new Request("https://example.test"),
      response: new Response(),
    };

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();
    const mockAudioMessages: Message[] = [
      {
        id: buildMessageId("1"),
        role: "user",
        parts: [
          { type: "text", text: "transcribe this" },
          {
            id: buildPartId("part-1"),
            type: "input_audio",
            media_asset_id: buildMediaAssetId("audio-upload-123"),
            media_type: "audio/wav",
            format: "wav",
          },
        ],
        session_id: null,
        user_id: null,
        parent_chat_message_id: null,
        created_at: new Date().toISOString(),
        isStreaming: false,
      },
    ];

    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: { temperature: 0.8 },
      messages: mockAudioMessages,
      abortSignal: abortController.signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: {
        model: "gpt-4",
        messages: [
          {
            role: "user",
            content: [
              { type: "text", text: "transcribe this" },
              {
                type: "input_audio",
                input_audio: {
                  data: buildMediaAssetId("audio-upload-123"),
                  format: "wav",
                },
              },
            ],
          },
        ],
        stream: true,
        temperature: 0.8,
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
  });

  it("includes text attachment content when sessionId is not provided", async () => {
    const mockResponse = {
      data: createDoneStream(),
      request: new Request("https://example.test"),
      response: new Response(),
    };

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();
    const mockMessagesWithTextAttachment: Message[] = [
      {
        id: buildMessageId("1"),
        role: "user",
        parts: [
          { type: "text", text: "Please review this file" },
          {
            id: buildPartId("part-1"),
            type: "text_attachment",
            filename: buildTextAttachmentFilename("notes.txt"),
            text: "attached file body",
          },
        ],
        session_id: null,
        user_id: null,
        parent_chat_message_id: null,
        created_at: new Date().toISOString(),
        isStreaming: false,
      },
    ];

    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: { temperature: 0.8 },
      messages: mockMessagesWithTextAttachment,
      abortSignal: abortController.signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: {
        model: "gpt-4",
        messages: [
          {
            role: "user",
            content: [
              { type: "text", text: "Please review this file" },
              { type: "text", text: "notes.txt:\nattached file body" },
            ],
          },
        ],
        stream: true,
        temperature: 0.8,
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
  });

  it("rejects a content part type it does not recognize instead of falling back to empty text", async () => {
    // Regression guard: the sessionless mapper previously swallowed unsupported
    // part types (e.g. ReasoningPart) into an empty text block. It must now
    // reject the request explicitly instead of sending a silently dropped part.
    const abortController = new AbortController();
    const mockMessagesWithUnhandledPart: Message[] = [
      {
        id: buildMessageId("1"),
        role: "assistant",
        parts: [
          { type: "text", text: "Here is my answer" },
          { id: buildPartId("part-1"), type: "reasoning", thinking: "internal reasoning trace" },
        ],
        session_id: null,
        user_id: null,
        parent_chat_message_id: null,
        created_at: new Date().toISOString(),
        isStreaming: false,
      },
    ];

    await expect(
      createChatStream({
        selectedModel: "gpt-4",
        chatParams: { temperature: 0.8 },
        messages: mockMessagesWithUnhandledPart,
        abortSignal: abortController.signal,
      }),
    ).rejects.toThrow();

    expect(chatCompletionsApiChatCompletionsPost).not.toHaveBeenCalled();
  });

  it("rejects a message with an empty parts array instead of sending empty content", async () => {
    const abortController = new AbortController();
    const mockMessagesWithEmptyParts: Message[] = [
      {
        id: buildMessageId("1"),
        role: "user",
        parts: [],
        session_id: null,
        user_id: null,
        parent_chat_message_id: null,
        created_at: new Date().toISOString(),
        isStreaming: false,
      },
    ];

    await expect(
      createChatStream({
        selectedModel: "gpt-4",
        chatParams: { temperature: 0.8 },
        messages: mockMessagesWithEmptyParts,
        abortSignal: abortController.signal,
      }),
    ).rejects.toThrow();

    expect(chatCompletionsApiChatCompletionsPost).not.toHaveBeenCalled();
  });

  it("keeps an attachment-only message with empty text valid on the sessionless path", async () => {
    const mockResponse = {
      data: createDoneStream(),
      request: new Request("https://example.test"),
      response: new Response(),
    };

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();
    const mockAttachmentOnlyMessages: Message[] = [
      {
        id: buildMessageId("1"),
        role: "user",
        parts: [
          { type: "text", text: "" },
          {
            id: buildPartId("part-1"),
            type: "image",
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("upload-123"),
          },
        ],
        session_id: null,
        user_id: null,
        parent_chat_message_id: null,
        created_at: new Date().toISOString(),
        isStreaming: false,
      },
    ];

    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: { temperature: 0.8 },
      messages: mockAttachmentOnlyMessages,
      abortSignal: abortController.signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: {
        model: "gpt-4",
        messages: [
          {
            role: "user",
            content: [
              { type: "text", text: "" },
              { type: "image_url", image_url: { url: buildMediaAssetId("upload-123") } },
            ],
          },
        ],
        stream: true,
        temperature: 0.8,
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
  });
});
