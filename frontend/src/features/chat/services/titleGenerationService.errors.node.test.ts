import { beforeEach, describe, expect, it, vi } from "vitest";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import { CLIENT_ERROR_CODE } from "@/types/errors";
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

vi.mock("@/lib/api-client", () => ({ apiClient: mockApiClient }));
vi.mock("@/types/api/sdk.gen", () => ({ chatCompletionsApiChatCompletionsPost: vi.fn() }));

describe("titleGenerationService.generateTitle response failures", () => {
  beforeEach(() => vi.clearAllMocks());

  it("should throw an empty-result client coded error when no title is generated", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce(completionResponse(""));

    await expect(
      titleGenerationService.generateTitle(messages, "prompt", testModel, {
        conversationModel: testModel,
        contextMaxChars: 3000,
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
      context: { hasGeneratedContent: false },
    });
  });

  it("should throw an invalid-response client coded error for invalid response format", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce({
      data: null,
      request: new Request("https://example.com"),
      response: new Response(),
    });

    await expect(
      titleGenerationService.generateTitle(messages, "prompt", testModel, {
        conversationModel: testModel,
        contextMaxChars: 3000,
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_INVALID_RESPONSE,
      context: { hasCompletionObject: false, hasChoicesField: false },
    });
  });

  it("should throw an invalid-response client coded error when the response object has no choices field", async () => {
    const messages = createMockMessages();

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValueOnce({
      data: { foo: "bar" },
      request: new Request("https://example.com"),
      response: new Response(),
    });

    await expect(
      titleGenerationService.generateTitle(messages, "prompt", testModel, {
        conversationModel: testModel,
        contextMaxChars: 3000,
      }),
    ).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_INVALID_RESPONSE,
      context: { hasCompletionObject: true, hasChoicesField: false },
    });
  });

  it("should handle API errors", async () => {
    const messages = createMockMessages();
    const error = new Error("API Error");

    vi.mocked(chatCompletionsApiChatCompletionsPost).mockRejectedValueOnce(error);

    await expect(
      titleGenerationService.generateTitle(messages, "prompt", testModel, {
        conversationModel: testModel,
        contextMaxChars: 3000,
      }),
    ).rejects.toThrow("API Error");
  });
});
