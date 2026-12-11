import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { apiClient } from "@/lib/api-client";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "./titleGenerationService";
import { createMockMessages } from "./titleGenerationService.test.utils";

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

describe("titleGenerationService reasoning effort", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("turns reasoning off for models that support reasoning effort", async () => {
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Fast title"));

    await titleGenerationService.generateTitle(createMockMessages(), "Generate a title", testModel, {
      conversationModel: testModel,
      contextMaxChars: 3000,
      modelCapabilities: { reasoning: "supported" },
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.objectContaining({ reasoning_effort: "none" }),
    });
  });

  it("omits reasoning effort when the model does not support reasoning", async () => {
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Plain title"));

    await titleGenerationService.generateTitle(createMockMessages(), "Generate a title", testModel, {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.not.objectContaining({ reasoning_effort: expect.anything() }),
    });
  });

  it("uses an explicit reasoning effort override from a before-stream-start workflow", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("title-reasoning-override"),
      name: "title reasoning override",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              type: "step.set.chat_params",
              params: { patch: { reasoning_effort: "high" } },
            },
          ],
        },
      ],
    };
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse("Detailed title"));

    await titleGenerationService.generateTitle(createMockMessages(), "Generate a title", testModel, {
      conversationModel: testModel,
      contextMaxChars: 3000,
      modelCapabilities: { reasoning: "supported" },
      automationWorkflows: [workflow],
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.objectContaining({ reasoning_effort: "high" }),
    });
  });
});
