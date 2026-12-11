import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import type { Message } from "@/types/chat";
import { CLIENT_ERROR_CODE } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "./titleGenerationService";
import { buildMessage, createMockMessages } from "./titleGenerationService.test.utils";

const mockApiClient = vi.hoisted(() => ({ mock: true }));
const testModel = trustedWireModelId("gpt-4");

const completionResponse = (content: string) => ({
  data: { choices: [{ message: { content } }] },
  request: new Request("https://example.com"),
  response: new Response(),
});

vi.mock("@/lib/api-client", () => ({
  apiClient: mockApiClient,
}));

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
}));

describe("titleGenerationService.generateMultipleTitles", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("should generate multiple titles from messages", async () => {
    const messages = createMockMessages();
    const prompt = "Generate 3 title suggestions";
    const model = testModel;

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse("1. Title One\n2. Title Two\n3. Title Three"),
    );

    const result = await titleGenerationService.generateMultipleTitles(messages, prompt, model, 2000, {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });

    expect(result).toEqual(["Title One", "Title Two", "Title Three"]);
    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: {
        model,
        messages: [
          { role: "user", content: "What is the capital of France?" },
          { role: "assistant", content: "The capital of France is Paris." },
          { role: "user", content: prompt },
        ],
        stream: false,
        max_completion_tokens: 2000,
      },
    });
  });

  it("should include the entire history when generating multiple titles", async () => {
    const prompt = "Generate a few punchy titles";
    const messages: Message[] = [
      buildMessage({ id: "msg-0", role: "system", text: "Stay concise." }),
      buildMessage({
        id: "msg-1",
        role: "user",
        text: "How do rockets work?",
        parent_chat_message_id: "msg-0",
      }),
      buildMessage({
        id: "msg-2",
        role: "assistant",
        parts: [{ type: "text", text: "Explanation about rockets." }],
        parent_chat_message_id: "msg-1",
      }),
      buildMessage({
        id: "msg-3",
        role: "user",
        text: "And what about fuel?",
        parent_chat_message_id: "msg-2",
      }),
    ];

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse("1. Rocket Science Basics"),
    );

    await titleGenerationService.generateMultipleTitles(messages, prompt, testModel, 2000, {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledTimes(1);
    const request = vi.mocked(chatCompletionsApiChatCompletionsPost).mock.calls[0]?.[0];
    expect(request?.body?.messages).toEqual([
      { role: "system", content: "Stay concise." },
      { role: "user", content: "How do rockets work?" },
      { role: "assistant", content: "Explanation about rockets." },
      { role: "user", content: "And what about fuel?" },
      { role: "user", content: prompt },
    ]);
  });

  it("should use custom max completion tokens when provided", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("1. Custom Token Title"));

    await titleGenerationService.generateMultipleTitles(messages, "prompt", testModel, 1200, {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });

    const request = vi.mocked(chatCompletionsApiChatCompletionsPost).mock.calls[0]?.[0];
    expect(request?.body?.max_completion_tokens).toBe(1200);
  });

  it("turns reasoning off for models that support reasoning effort", async () => {
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("1. Fast Title"));

    await titleGenerationService.generateMultipleTitles(createMockMessages(), "prompt", testModel, 1200, {
      conversationModel: testModel,
      contextMaxChars: 3000,
      modelCapabilities: { reasoning: "supported" },
    });

    const request = vi.mocked(chatCompletionsApiChatCompletionsPost).mock.calls[0]?.[0];
    expect(request?.body?.reasoning_effort).toBe("none");
  });

  it("should remove numbering from titles", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse("1. First Title\n2) Second Title\n3- Third Title\n4] Fourth Title"),
    );

    const result = await titleGenerationService.generateMultipleTitles(messages, "prompt", testModel, 2000, {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });

    expect(result).toEqual(["First Title", "Second Title", "Third Title", "Fourth Title"]);
  });

  it("normalizes candidates to the shared title length contract", async () => {
    const longTitle = `   ${"A".repeat(600)}   `;
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse(`1. ${longTitle}\n2. "  Useful title  "`),
    );

    const result = await titleGenerationService.generateMultipleTitles(
      createMockMessages(),
      "prompt",
      testModel,
      2000,
      { conversationModel: testModel, contextMaxChars: 3000 },
    );

    expect(result[0]).toHaveLength(500);
    expect(result[0]).toBe(`${"A".repeat(497)}...`);
    expect(result[1]).toBe("Useful title");
  });

  it("should filter out empty lines", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse("1. Title One\n\n2. Title Two\n   \n3. Title Three"),
    );

    const result = await titleGenerationService.generateMultipleTitles(messages, "prompt", testModel, 2000, {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });

    expect(result).toEqual(["Title One", "Title Two", "Title Three"]);
  });

  it("should throw a messages-required client coded error for empty messages array", async () => {
    await expect(
      titleGenerationService.generateMultipleTitles([], "prompt", testModel, 2000, {
        conversationModel: testModel,
        contextMaxChars: 3000,
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
      context: { messageCount: 0 },
    });
  });

  it("should throw an empty-result client coded error when no titles are generated", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse(""));

    await expect(
      titleGenerationService.generateMultipleTitles(messages, "prompt", testModel, 2000, {
        conversationModel: testModel,
        contextMaxChars: 3000,
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
      context: { hasGeneratedContent: false },
    });
  });

  it("should throw a no-valid-candidates client coded error when only empty titles are generated", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("1. \n2. \n3. "));

    await expect(
      titleGenerationService.generateMultipleTitles(messages, "prompt", testModel, 2000, {
        conversationModel: testModel,
        contextMaxChars: 3000,
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_NO_VALID_CANDIDATES,
      context: { candidateCount: 0 },
    });
  });

  it("should handle various bullet formats", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse("- Title with dash\n* Title with asterisk\n• Title with bullet\n→ Title with arrow"),
    );

    const result = await titleGenerationService.generateMultipleTitles(messages, "prompt", testModel, 2000, {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });

    expect(result).toHaveLength(4);
    expect(result[0]).toBe("Title with dash");
  });

  it("preserves leading digits that are part of the actual title", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse(
        "1 and 1 calculation  \nSimple addition  \nWhat is 1 plus 1?  \nMath fundamentals  \nThe answer is 2",
      ),
    );

    const result = await titleGenerationService.generateMultipleTitles(messages, "prompt", testModel, 2000, {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });

    expect(result).toEqual([
      "1 and 1 calculation",
      "Simple addition",
      "What is 1 plus 1?",
      "Math fundamentals",
      "The answer is 2",
    ]);
  });

  it("removes numbering and bullet prefixes when they are present", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse("1. Physics\n2) Chemistry\n- Biology\n• Math"),
    );

    const result = await titleGenerationService.generateMultipleTitles(messages, "prompt", testModel, 2000, {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });

    expect(result).toEqual(["Physics", "Chemistry", "Biology", "Math"]);
  });
});
