import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
import { createChatStream } from "./chatStream";

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
  sendChatMessageApiSessionsSessionIdMessagesPost: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {
    baseUrl: "http://localhost:8000",
  },
}));

import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";

const createJsonChunkStream = () =>
  new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode('data: {"id":"chunk-1"}\n\n'));
      controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
      controller.close();
    },
  });

describe("createChatStream - Parameters", () => {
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

  it("calls API with correct parameters", async () => {
    const mockStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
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
    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: {
        temperature: 0.81,
        top_p: 0.82,
        frequency_penalty: 0.83,
        presence_penalty: 0.84,
        max_completion_tokens: 850,
        seed: 86,
      },
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: {
        model: "gpt-4",
        messages: [{ role: "user", content: "Hello" }],
        stream: true,
        temperature: 0.81,
        top_p: 0.82,
        frequency_penalty: 0.83,
        presence_penalty: 0.84,
        max_completion_tokens: 850,
        seed: 86,
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
  });

  it("removes null and undefined values from chatParams before sending request", async () => {
    const mockStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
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
    const chatParamsWithNulls: ChatParams = {
      temperature: 0.8,
      function_call: null,
      top_p: undefined,
      max_tokens: 200,
    };

    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: chatParamsWithNulls,
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: {
        model: "gpt-4",
        messages: [{ role: "user", content: "Hello" }],
        stream: true,
        temperature: 0.8,
        max_tokens: 200,
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
  });

  it("includes max_completion_tokens parameter in request", async () => {
    const mockStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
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
    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: {
        temperature: 0.8,
        max_completion_tokens: 500,
      },
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: {
        model: "gpt-4",
        messages: [{ role: "user", content: "Hello" }],
        stream: true,
        temperature: 0.8,
        max_completion_tokens: 500,
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
  });

  it("sends reasoning effort as a top-level direct completion parameter", async () => {
    const mockResponse = {
      data: new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
          controller.close();
        },
      }),
      request: new Request("https://example.test"),
      response: new Response(),
    };
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: { reasoning_effort: "high" },
      messages: mockMessages,
      abortSignal: new AbortController().signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({ reasoning_effort: "high" }),
      }),
    );
  });

  it("sends JSON Schema as a top-level direct completion parameter", async () => {
    const mockResponse = {
      data: new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
          controller.close();
        },
      }),
      request: new Request("https://example.test"),
      response: new Response(),
    };
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);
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
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({ response_format: responseFormat }),
      }),
    );
  });

  it("includes seed parameter in request", async () => {
    const mockStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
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
    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: {
        temperature: 0.7,
        seed: 12345,
      },
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: {
        model: "gpt-4",
        messages: [{ role: "user", content: "Hello" }],
        stream: true,
        temperature: 0.7,
        seed: 12345,
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
  });

  it("includes all chat parameters in request", async () => {
    const mockStream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode("data: [DONE]\n\n"));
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
    await createChatStream({
      selectedModel: "gpt-4",
      chatParams: {
        temperature: 0.8,
        max_completion_tokens: 500,
        top_p: 0.9,
        frequency_penalty: 0.5,
        presence_penalty: 0.6,
        seed: 99999,
      },
      messages: mockMessages,
      abortSignal: abortController.signal,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: {
        model: "gpt-4",
        messages: [{ role: "user", content: "Hello" }],
        stream: true,
        temperature: 0.8,
        max_completion_tokens: 500,
        top_p: 0.9,
        frequency_penalty: 0.5,
        presence_penalty: 0.6,
        seed: 99999,
      },
      signal: abortController.signal,
      parseAs: "stream",
    });
  });

  it("resolves the stream from a cloned response body when the original body is locked", async () => {
    const cloneStream = createJsonChunkStream();
    const lockedResponse = new Response(new ReadableStream());
    lockedResponse.body?.getReader();
    const cloneResponse = new Response(cloneStream);
    vi.spyOn(lockedResponse, "clone").mockReturnValue(cloneResponse);
    const mockResponse = {
      data: null,
      request: new Request("https://example.test"),
      response: lockedResponse,
    };
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    const iterable = await createChatStream({
      selectedModel: "gpt-4",
      chatParams: {},
      messages: mockMessages,
      abortSignal: new AbortController().signal,
    });

    const iterator = iterable[Symbol.asyncIterator]();
    await expect(iterator.next()).resolves.toEqual({
      value: { id: "chunk-1" },
      done: false,
    });
    expect(mockResponse.response.clone).toHaveBeenCalledOnce();
  });

  it("throws when a streaming response cannot provide a readable body", async () => {
    const cloneError = new Error("clone failed");
    const lockedResponse = new Response(new ReadableStream());
    lockedResponse.body?.getReader();
    vi.spyOn(lockedResponse, "clone").mockImplementation(() => {
      throw cloneError;
    });
    const mockResponse = {
      data: null,
      request: new Request("https://example.test"),
      response: lockedResponse,
    };
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue(mockResponse);

    await expect(
      createChatStream({
        selectedModel: "gpt-4",
        chatParams: {},
        messages: mockMessages,
        abortSignal: new AbortController().signal,
      }),
    ).rejects.toThrow("No ReadableStream found in response");
    expect(console.warn).toHaveBeenCalledWith("Failed to clone streaming response:", cloneError);
  });
});
