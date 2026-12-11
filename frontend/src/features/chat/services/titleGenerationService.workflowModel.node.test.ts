import { describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { BEFORE_STREAM_START_REQUEST_SOURCE_MODE } from "@/types/workflow/contracts.gen";
import { titleGenerationService } from "./titleGenerationService";
import { createMockMessages } from "./titleGenerationService.test.utils";

const mockApiClient = vi.hoisted(() => ({ mock: true }));

vi.mock("@/lib/api-client", () => ({ apiClient: mockApiClient }));
vi.mock("@/types/api/sdk.gen", () => ({ chatCompletionsApiChatCompletionsPost: vi.fn() }));

describe("titleGenerationService workflow conversation model", () => {
  it("returns an AUTO workflow title override without a model completion", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("title-override-workflow"),
      name: "title override workflow",
      enabled: true,
      events: [
        {
          id: "title-event",
          trigger: "trigger.chat.before_stream_start",
          when: {
            "==": [{ var: "event.chat.conversation_model" }, "provider/conversation-model"],
          },
          steps: [{ type: "step.set.title_override", params: { title_format: "Translation {date}" } }],
        },
      ],
    };

    const title = await titleGenerationService.generateTitle(createMockMessages(), "prompt", null, {
      conversationModel: trustedWireModelId("provider/conversation-model"),
      contextMaxChars: 3000,
      automationWorkflows: [workflow],
      sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
    });

    expect(title).toMatch(/^Translation \d{4}-\d{2}-\d{2}$/);
    expect(chatCompletionsApiChatCompletionsPost).not.toHaveBeenCalled();
  });
});
