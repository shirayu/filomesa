import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
import { createChatStream } from "./chatStream";

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {
    baseUrl: "http://localhost:8000",
  },
}));

import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";

describe("createChatStream - Error Handling", () => {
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

  const mockChatParams: ChatParams = {
    temperature: 0.7,
    max_tokens: 100,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(console, "warn").mockImplementation(() => {});
  });

  it("handles API request failure", async () => {
    const mockError = new Error("API request failed");
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockRejectedValue(mockError);

    const abortController = new AbortController();

    await expect(
      createChatStream({
        selectedModel: "gpt-3.5-turbo",
        chatParams: mockChatParams,
        messages: mockMessages,
        abortSignal: abortController.signal,
      }),
    ).rejects.toThrow("API request failed");
  });

  it("throws error when streaming error is received", async () => {
    const mockStreamData = `data: {"choices":[{"delta":{"content":"Hello"}}]}

data: {"error":{"detail":"Model unavailable","error_id":"11111111-1111-4111-8111-111111111111","error_code":"error.chat.modelUnavailable","category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z","type":"model_error"}}

data: [DONE]

`;

    const mockStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(mockStreamData));
        controller.close();
      },
    });

    const mockResponse = {
      data: mockStream,
      request: new Request("https://example.test"),
      response: new Response(),
    };

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();
    const asyncIterable = await createChatStream({
      selectedModel: "gpt-3.5-turbo",
      chatParams: mockChatParams,
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    await expect(async () => {
      for await (const _chunk of asyncIterable) {
        // Iterating should throw when error is encountered
      }
    }).rejects.toThrow("Model unavailable");
  });

  it("throws a protocol error when the backend error response is malformed", async () => {
    const mockStreamData = `data: {"error":{"type":"streaming_error"}}

data: [DONE]

`;

    const mockStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(mockStreamData));
        controller.close();
      },
    });

    const mockResponse = {
      data: mockStream,
      request: new Request("https://example.test"),
      response: new Response(),
    };

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();
    const asyncIterable = await createChatStream({
      selectedModel: "gpt-3.5-turbo",
      chatParams: mockChatParams,
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    await expect(async () => {
      for await (const _chunk of asyncIterable) {
        // Iterating should throw when error is encountered
      }
    }).rejects.toThrow("Streaming response contained malformed data.");
  });

  it("throws streaming error when error chunk is split across reader chunks", async () => {
    const part1 = `data: {"error":{"detail":"Model un`;
    const part2 = `available","error_id":"11111111-1111-4111-8111-111111111111","error_code":"error.chat.modelUnavailable","category":"chat","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z","type":"model_error"}}\n\ndata: [DONE]\n\n`;

    const mockStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(part1));
        controller.enqueue(new TextEncoder().encode(part2));
        controller.close();
      },
    });

    const mockResponse = {
      data: mockStream,
      request: new Request("https://example.test"),
      response: new Response(),
    };

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();
    const asyncIterable = await createChatStream({
      selectedModel: "gpt-3.5-turbo",
      chatParams: mockChatParams,
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    await expect(async () => {
      for await (const _chunk of asyncIterable) {
        // Iterating should throw when split error chunk is reconstructed
      }
    }).rejects.toThrow("Model unavailable");
  });
});
