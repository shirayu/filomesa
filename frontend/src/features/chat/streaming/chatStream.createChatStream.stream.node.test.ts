import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { createChatStream } from "./chatStream";
import { StreamingProtocolError } from "./chatStream.errors";

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
  sendChatMessageApiSessionsSessionIdMessagesPost: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {
    baseUrl: "http://localhost:8000",
  },
}));

import {
  chatCompletionsApiChatCompletionsPost,
  sendChatMessageApiSessionsSessionIdMessagesPost,
} from "@/types/api/sdk.gen";

describe("createChatStream - Stream Processing", () => {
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

  it("creates async iterable from ReadableStream in response.data", async () => {
    const mockStreamData = `data: {"choices":[{"delta":{"content":"Hello"}}]}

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
      selectedModel: trustedWireModelId("gpt-3.5-turbo"),
      chatParams: mockChatParams,
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    const results = [];
    for await (const chunk of asyncIterable) {
      results.push(chunk);
    }

    expect(results).toHaveLength(1);
    expect(results[0]).toEqual({
      choices: [{ delta: { content: "Hello" } }],
    });
  });

  it("creates async iterable from ReadableStream in response.response.body", async () => {
    const mockStreamData = `data: {"choices":[{"delta":{"content":"World"}}]}

data: [DONE]

`;

    const mockStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(mockStreamData));
        controller.close();
      },
    });

    const mockResponse = {
      data: null,
      request: new Request("https://example.test"),
      response: new Response(mockStream),
    };

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();
    const asyncIterable = await createChatStream({
      selectedModel: "gpt-3.5-turbo",
      chatParams: mockChatParams,
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    const results = [];
    for await (const chunk of asyncIterable) {
      results.push(chunk);
    }

    expect(results).toHaveLength(1);
    expect(results[0]).toEqual({
      choices: [{ delta: { content: "World" } }],
    });
  });

  it("throws error when no ReadableStream found", async () => {
    const mockResponse = {
      data: null,
      request: new Request("https://example.test"),
      response: new Response(),
    };

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const abortController = new AbortController();

    await expect(
      createChatStream({
        selectedModel: "gpt-3.5-turbo",
        chatParams: mockChatParams,
        messages: mockMessages,
        abortSignal: abortController.signal,
      }),
    ).rejects.toThrow("No ReadableStream found in response");
  });

  it("uses a cloned response body when the original response body is locked", async () => {
    const cloneStreamData = `data: {"choices":[{"delta":{"content":"clone"}}]}

data: [DONE]

`;
    const cloneStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(cloneStreamData));
        controller.close();
      },
    });

    const lockedResponse = new Response(new ReadableStream());
    lockedResponse.body?.getReader();
    const cloneResponse = new Response(cloneStream);
    vi.spyOn(lockedResponse, "clone").mockReturnValue(cloneResponse);
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue({
      data: null,
      request: new Request("https://example.test"),
      response: lockedResponse,
    });

    const asyncIterable = await createChatStream({
      selectedModel: "gpt-3.5-turbo",
      chatParams: mockChatParams,
      messages: mockMessages,
      abortSignal: new AbortController().signal,
    });

    const results = [];
    for await (const chunk of asyncIterable) {
      results.push(chunk);
    }
    expect(results).toEqual([{ choices: [{ delta: { content: "clone" } }] }]);
  });

  it("rejects persisted stream requests without a user message or assistant id", async () => {
    const params = {
      selectedModel: "gpt-3.5-turbo",
      chatParams: mockChatParams,
      abortSignal: new AbortController().signal,
      sessionId: buildSessionId("session-1"),
    };

    await expect(createChatStream({ ...params, messages: [] })).rejects.toThrow("No messages to send");
    await expect(createChatStream({ ...params, messages: mockMessages })).rejects.toThrow(
      "No assistant message ID for persisted stream",
    );
    expect(sendChatMessageApiSessionsSessionIdMessagesPost).not.toHaveBeenCalled();
  });

  it("yields valid data before terminating on malformed JSON in the same read", async () => {
    const mockStreamData = `data: {"choices":[{"delta":{"content":"Hello"}}]}

data: {invalid json}

data: {"choices":[{"delta":{"content":"World"}}]}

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

    const iterator = asyncIterable[Symbol.asyncIterator]();

    await expect(iterator.next()).resolves.toEqual({
      done: false,
      value: { choices: [{ delta: { content: "Hello" } }] },
    });
    await expect(iterator.next()).rejects.toBeInstanceOf(StreamingProtocolError);
    expect(mockStream.locked).toBe(false);
  });

  it("handles split SSE lines across reader chunks", async () => {
    const part1 = `data: {"choices":[{"delta":{"content":"H`;
    const part2 = `ello","reasoning_content":"Think"}}]}\n\ndata: [DONE]\n\n`;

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

    const results = [];
    for await (const chunk of asyncIterable) {
      results.push(chunk);
    }

    expect(results).toHaveLength(1);
    expect(results[0]).toEqual({
      choices: [{ delta: { content: "Hello", reasoning_content: "Think" } }],
    });
  });
});
