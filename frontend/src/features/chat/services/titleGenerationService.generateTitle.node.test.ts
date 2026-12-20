import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { apiClient } from "@/lib/api-client";
import { buildMediaAssetId, buildPartId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { CHAT_TITLE_MAX_LENGTH } from "@/types/api/contracts.gen";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import type { Message } from "@/types/chat";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "./titleGenerationService";
import { buildMessage, createMockMessages } from "./titleGenerationService.test.utils";

const mockApiClient = vi.hoisted(() => ({ mock: true }));
const testModel = trustedWireModelId("gpt-4");
const titleGenerationOptions = { conversationModel: testModel, contextMaxChars: 3000 };

const completionResponse = (content: string) => ({
  data: { choices: [{ message: { content } }] },
  request: new Request("https://example.com"),
  response: new Response(),
});

const appendWorkflow = (text: string): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId(`title-append-${text}`),
  name: "title append workflow",
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
  events: [
    {
      id: "title-event",
      trigger: "trigger.chat.before_stream_start",
      when: true,
      steps: [{ type: "step.append.request_message", params: { role: "assistant", content_template: text } }],
    },
  ],
});

vi.mock("@/lib/api-client", () => ({
  apiClient: mockApiClient,
}));

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
}));

describe("titleGenerationService.generateTitle", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("should generate a title from messages", async () => {
    const messages = createMockMessages();
    const prompt = "Generate a brief title for this conversation";
    const model = testModel;

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse("Capital of France Discussion"),
    );

    const result = await titleGenerationService.generateTitle(messages, prompt, model, {
      ...titleGenerationOptions,
    });

    expect(result).toBe("Capital of France Discussion");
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
        max_completion_tokens: 512,
      },
    });
  });

  it("never sends response_format, so composer structured output cannot leak into title generation", async () => {
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Plain title"));

    await titleGenerationService.generateTitle(createMockMessages(), "Generate a title", testModel, {
      ...titleGenerationOptions,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.not.objectContaining({ response_format: expect.anything() }),
    });
  });

  it("does not send sampling parameters that reasoning models may reject", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Reasoning model title"));

    await titleGenerationService.generateTitle(messages, "Generate a title", trustedWireModelId("reasoning-model"), {
      ...titleGenerationOptions,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.not.objectContaining({ temperature: expect.anything() }),
    });
  });

  it("includes supported image and input audio parts when media consent is enabled", async () => {
    const imageAssetId = buildMediaAssetId("title-image");
    const audioAssetId = buildMediaAssetId("title-audio");
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Multimodal title"));

    await titleGenerationService.generateTitle(
      [
        buildMessage({
          role: "user",
          parts: [
            { type: "text", text: "Describe these attachments" },
            {
              id: buildPartId("title-image-part"),
              type: "image",
              media_asset_id: imageAssetId,
              media_type: "image/png",
            },
          ],
        }),
        buildMessage({
          role: "assistant",
          parts: [
            {
              id: buildPartId("title-audio-part"),
              type: "input_audio",
              media_asset_id: audioAssetId,
              media_type: "audio/wav",
              format: "wav",
            },
          ],
        }),
      ],
      "Generate a title",
      testModel,
      {
        ...titleGenerationOptions,
        titleGenerationMediaEnabled: true,
        modelCapabilities: { image_input: "supported", audio_input: "supported" },
      },
    );

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          messages: [
            {
              role: "user",
              content: [
                { type: "text", text: "Describe these attachments" },
                { type: "image_url", image_url: { url: imageAssetId } },
              ],
            },
            {
              role: "assistant",
              content: [{ type: "input_audio", input_audio: { data: audioAssetId, format: "wav" } }],
            },
            { role: "user", content: "Generate a title" },
          ],
        }),
      }),
    );
  });

  it("drops unknown and unsupported media while keeping meaningful text", async () => {
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Text fallback"));

    await titleGenerationService.generateTitle(
      [
        buildMessage({
          parts: [
            { type: "text", text: "Keep this context" },
            {
              id: buildPartId("unknown-image-part"),
              type: "image",
              media_asset_id: buildMediaAssetId("unknown-image"),
              media_type: "image/png",
            },
          ],
        }),
      ],
      "Generate a title",
      testModel,
      {
        ...titleGenerationOptions,
        titleGenerationMediaEnabled: true,
        modelCapabilities: { image_input: "unknown" },
      },
    );

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          messages: [
            { role: "user", content: "Keep this context" },
            { role: "user", content: "Generate a title" },
          ],
        }),
      }),
    );
  });

  it("rejects a media-only request when capability filtering removes every media part", async () => {
    await expect(
      titleGenerationService.generateTitle(
        [
          buildMessage({
            parts: [
              {
                id: buildPartId("unsupported-image-part"),
                type: "image",
                media_asset_id: buildMediaAssetId("unsupported-image"),
                media_type: "image/png",
              },
            ],
          }),
        ],
        "Generate a title",
        testModel,
        {
          ...titleGenerationOptions,
          titleGenerationMediaEnabled: true,
          modelCapabilities: { image_input: "unsupported" },
        },
      ),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
      context: { messageCount: 1, filteredMessageCount: 0 },
    });
    expect(chatCompletionsApiChatCompletionsPost).not.toHaveBeenCalled();
  });

  it("should send the full conversation history in the payload", async () => {
    const prompt = "Generate a concise title for this conversation";
    const messages: Message[] = [
      buildMessage({ id: "msg-0", role: "system", text: "You are a helpful assistant." }),
      buildMessage({
        id: "msg-1",
        role: "user",
        text: "First exchange?",
        parent_chat_message_id: "msg-0",
      }),
      buildMessage({
        id: "msg-2",
        role: "assistant",
        text: "First answer.",
        parent_chat_message_id: "msg-1",
      }),
      buildMessage({
        id: "msg-3",
        role: "user",
        text: "Second question?",
        parent_chat_message_id: "msg-2",
      }),
      buildMessage({
        id: "msg-4",
        role: "assistant",
        text: "Second answer.",
        parent_chat_message_id: "msg-3",
      }),
    ];

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Conversation Summary"));

    await titleGenerationService.generateTitle(messages, prompt, testModel, {
      ...titleGenerationOptions,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledTimes(1);
    const request = vi.mocked(chatCompletionsApiChatCompletionsPost).mock.calls[0]?.[0];
    expect(request?.body?.messages).toEqual([
      { role: "system", content: "You are a helpful assistant." },
      { role: "user", content: "First exchange?" },
      { role: "assistant", content: "First answer." },
      { role: "user", content: "Second question?" },
      { role: "assistant", content: "Second answer." },
      { role: "user", content: prompt },
    ]);
  });

  it("normalizes blank context and uses the default prompt", async () => {
    const messages = [
      buildMessage({ id: "blank", role: "user", text: "   " }),
      buildMessage({ id: "valid", role: "assistant", text: "  meaningful context  " }),
    ];
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Normalized title"));

    await titleGenerationService.generateTitle(messages, " \t", testModel, {
      ...titleGenerationOptions,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.objectContaining({
        messages: [
          { role: "assistant", content: "meaningful context" },
          {
            role: "user",
            content:
              "Generate a concise title for this conversation in English. Return only the title text without quotes or extra formatting.",
          },
        ],
      }),
    });
  });

  it("requires meaningful conversation context after normalization", async () => {
    const messages = [buildMessage({ id: "blank", role: "user", text: " \n\t" })];

    await expect(
      titleGenerationService.generateTitle(messages, "prompt", testModel, {
        ...titleGenerationOptions,
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
    });
    expect(chatCompletionsApiChatCompletionsPost).not.toHaveBeenCalled();
  });

  it("uses the normalized workflow request result for the provider payload", async () => {
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Workflow title"));

    await titleGenerationService.generateTitle(createMockMessages(), "prompt", testModel, {
      ...titleGenerationOptions,
      automationWorkflows: [appendWorkflow("workflow tail")],
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.objectContaining({
        messages: [
          { role: "user", content: "What is the capital of France?" },
          { role: "assistant", content: "The capital of France is Paris." },
          { role: "user", content: "prompt" },
          { role: "assistant", content: "workflow tail" },
        ],
      }),
    });
  });

  it("preserves supported media when an append workflow changes the title request", async () => {
    const imageAssetId = buildMediaAssetId("workflow-image");
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Workflow media title"));

    await titleGenerationService.generateTitle(
      [
        buildMessage({
          parts: [
            { type: "text", text: "Image context" },
            {
              id: buildPartId("workflow-image-part"),
              type: "image",
              media_asset_id: imageAssetId,
              media_type: "image/png",
            },
          ],
        }),
      ],
      "prompt",
      testModel,
      {
        ...titleGenerationOptions,
        automationWorkflows: [appendWorkflow("workflow tail")],
        titleGenerationMediaEnabled: true,
        modelCapabilities: { image_input: "supported" },
      },
    );

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          messages: [
            {
              role: "user",
              content: [
                { type: "text", text: "Image context" },
                { type: "image_url", image_url: { url: imageAssetId } },
              ],
            },
            { role: "user", content: "prompt" },
            { role: "assistant", content: "workflow tail" },
          ],
        }),
      }),
    );
  });

  it("should remove quotes from generated title", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse('"Title with quotes"'));

    const result = await titleGenerationService.generateTitle(messages, "prompt", testModel, {
      ...titleGenerationOptions,
    });

    expect(result).toBe("Title with quotes");
  });

  it("removes a list prefix and rejects a candidate that normalizes to empty", async () => {
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse('1. ""'));

    await expect(
      titleGenerationService.generateTitle(createMockMessages(), "prompt", testModel, {
        ...titleGenerationOptions,
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
      context: { hasNormalizedTitle: false },
    });
  });

  it("should remove single quotes from generated title", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(
      completionResponse("'Title with single quotes'"),
    );

    const result = await titleGenerationService.generateTitle(messages, "prompt", testModel, {
      ...titleGenerationOptions,
    });

    expect(result).toBe("Title with single quotes");
  });

  it("should truncate long titles to the backend title length contract", async () => {
    const messages = createMockMessages();
    const longTitle = "A".repeat(CHAT_TITLE_MAX_LENGTH + 50);

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse(longTitle));

    const result = await titleGenerationService.generateTitle(messages, "prompt", testModel, {
      ...titleGenerationOptions,
    });

    expect(result).toHaveLength(CHAT_TITLE_MAX_LENGTH);
    expect(result).toBe(`${"A".repeat(CHAT_TITLE_MAX_LENGTH - 3)}...`);
  });

  it("should filter out messages with null or undefined content", async () => {
    const messagesWithNulls: Message[] = [
      buildMessage({ id: "msg-1", role: "user", text: "Valid message", parent_chat_message_id: null }),
      buildMessage({ id: "msg-2", role: "assistant", parts: [], parent_chat_message_id: "msg-1" }),
      buildMessage({ id: "msg-3", role: "user", parts: [], parent_chat_message_id: "msg-2" }),
      buildMessage({
        id: "msg-4",
        role: "assistant",
        parts: [{ type: "text", text: "Another valid message" }],
        parent_chat_message_id: "msg-3",
      }),
    ];

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Test Title"));

    await titleGenerationService.generateTitle(messagesWithNulls, "prompt", testModel, {
      ...titleGenerationOptions,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.objectContaining({
        messages: [
          { role: "user", content: "Valid message" },
          { role: "assistant", content: "Another valid message" },
          { role: "user", content: "prompt" },
        ],
      }),
    });
  });

  it("should throw a messages-required client coded error for empty messages array", async () => {
    await expect(
      titleGenerationService.generateTitle([], "prompt", testModel, {
        ...titleGenerationOptions,
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
      context: { messageCount: 0 },
    });
    await expect(
      titleGenerationService.generateTitle([], "prompt", testModel, {
        ...titleGenerationOptions,
      }),
    ).rejects.toBeInstanceOf(ClientCodedError);
  });
});
