import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { buildMediaAssetId, buildPartId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import type { Message } from "@/types/chat";
import { CLIENT_ERROR_CODE } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "./titleGenerationService";
import { buildMessage } from "./titleGenerationService.test.utils";

const mockApiClient = vi.hoisted(() => ({ mock: true }));
const testModel = trustedWireModelId("gpt-4");

const completionResponse = (content: string) => ({
  data: { choices: [{ message: { content } }] },
  request: new Request("https://example.com"),
  response: new Response(),
});

const replaceWorkflow = (text: string): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId(`title-replace-${text}`),
  name: "title replace workflow",
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
  events: [
    {
      id: "title-replace-event",
      trigger: "trigger.chat.before_stream_start",
      when: true,
      steps: [
        {
          type: "step.set.request_context",
          params: {
            request_messages: [
              {
                role: "assistant",
                text_content: text,
                parts: [{ type: "text", text }],
              },
            ],
          },
        },
      ],
    },
  ],
});

vi.mock("@/lib/api-client", () => ({
  apiClient: mockApiClient,
}));

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
}));

describe("titleGenerationService.generateTitle media contract", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("uses only replacement workflow messages and does not re-add original media", async () => {
    const imageAssetId = buildMediaAssetId("replace-image");
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Replaced title"));

    await titleGenerationService.generateTitle(
      [
        buildMessage({
          parts: [
            { type: "text", text: "Original context" },
            {
              id: buildPartId("replace-image-part"),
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
        conversationModel: testModel,
        contextMaxChars: 3000,
        automationWorkflows: [replaceWorkflow("Replacement context")],
        titleGenerationMediaEnabled: true,
        modelCapabilities: { image_input: "supported" },
      },
    );

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          messages: [{ role: "assistant", content: "Replacement context" }],
        }),
      }),
    );
  });

  it("drops malformed media and keeps meaningful text context", async () => {
    const malformedImage = {
      id: buildPartId("malformed-image-part"),
      type: "image",
      media_asset_id: buildMediaAssetId("malformed-image"),
      media_type: "image/png",
    } satisfies Extract<Message["parts"][number], { type: "image" }>;
    Reflect.deleteProperty(malformedImage, "media_type");
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Text fallback"));

    await titleGenerationService.generateTitle(
      [buildMessage({ parts: [{ type: "text", text: "Keep this context" }, malformedImage] })],
      "prompt",
      testModel,
      {
        conversationModel: testModel,
        contextMaxChars: 3000,
        titleGenerationMediaEnabled: true,
        modelCapabilities: { image_input: "supported" },
      },
    );

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          messages: [
            { role: "user", content: "Keep this context" },
            { role: "user", content: "prompt" },
          ],
        }),
      }),
    );
  });

  it("fails closed without calling the provider for media-only malformed context", async () => {
    const malformedAudio = {
      id: buildPartId("malformed-audio-part"),
      type: "input_audio",
      media_asset_id: buildMediaAssetId("malformed-audio"),
      media_type: "audio/wav",
      format: "wav",
    } satisfies Extract<Message["parts"][number], { type: "input_audio" }>;
    Reflect.deleteProperty(malformedAudio, "format");

    await expect(
      titleGenerationService.generateTitle([buildMessage({ parts: [malformedAudio] })], "prompt", testModel, {
        conversationModel: testModel,
        contextMaxChars: 3000,
        titleGenerationMediaEnabled: true,
        modelCapabilities: { audio_input: "supported" },
      }),
    ).rejects.toMatchObject({ code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED });
    expect(chatCompletionsApiChatCompletionsPost).not.toHaveBeenCalled();
  });
});
