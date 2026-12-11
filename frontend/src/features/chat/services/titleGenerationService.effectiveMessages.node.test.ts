import { beforeEach, describe, expect, it, vi } from "vitest";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import { CLIENT_ERROR_CODE } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import * as requestResolver from "./requestResolver";
import { titleGenerationService } from "./titleGenerationService";
import { createMockMessages } from "./titleGenerationService.test.utils";

const mockApiClient = vi.hoisted(() => ({ mock: true }));
const testModel = trustedWireModelId("gpt-4");

vi.mock("@/lib/api-client", () => ({
  apiClient: mockApiClient,
}));

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
}));

describe("titleGenerationService effective request diagnostic context", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("records when workflow processing removes every effective request message", async () => {
    vi.spyOn(requestResolver, "resolveStreamPayload").mockResolvedValueOnce({
      effectiveChatParams: { max_completion_tokens: 512 },
      effectiveChatPromptConfig: null,
      providerRequestOptions: null,
      effectiveRequestMessages: [],
      contextSelection: { message_ids: [] },
      requestMessagesMode: "replace",
      automationRequestMessagesDelta: [],
      requestMessagesMutationStartIndex: 0,
      titleOverride: null,
    });

    await expect(
      titleGenerationService.generateTitle(createMockMessages(), "prompt", testModel, {
        conversationModel: testModel,
        contextMaxChars: 3000,
        automationWorkflows: [],
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
      context: { effectiveMessageCount: 0 },
    });
    expect(chatCompletionsApiChatCompletionsPost).not.toHaveBeenCalled();
  });
});
