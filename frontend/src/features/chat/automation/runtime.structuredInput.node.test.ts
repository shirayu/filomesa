import { describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { applyBeforeStreamStartAutomation } from "./runtime";
import type { BeforeStreamStartTriggerEvent, WorkflowDefinition } from "./types";

vi.mock("uuid", async (importOriginal) => {
  const actual = await importOriginal<typeof import("uuid")>();
  return { ...actual, v4: vi.fn(() => "uuid-structured-input-test") };
});

const createEvent = (): BeforeStreamStartTriggerEvent => ({
  trigger: "trigger.chat.before_stream_start",
  event: {
    chat: {
      selected_model: trustedWireModelId("gpt-4o-mini"),
      conversation_model: trustedWireModelId("gpt-4o-mini"),
      chat_params: { temperature: 0.7 },
      chat_prompt_config: null,
    },
    request: {
      messages: [],
      assistant_message_id: "assistant-structured-input",
      regenerating_source_message_id: null,
      continuation_source_message_id: null,
      has_initial_content: false,
    },
  },
});

describe("structured workflow input execution", () => {
  it("passes structured input rows through a whole template expression into provider options", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.structured-input"),
      name: "structured input",
      enabled: true,
      execution_priority: 100,
      inputs: {
        glossary: {
          type: "rows",
          label: "Glossary",
          columns: [
            { name: "source", label: "Source", required: true },
            { name: "target", label: "Target", required: true },
          ],
          default: [{ source: "cat", target: "neko" }],
        },
      },
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.before_stream_start",
          steps: [
            {
              type: "step.set.provider_options",
              params: { chat_template_kwargs: { glossary: "{{ inputs.glossary }}" } },
            },
          ],
        },
      ],
    };

    const result = await applyBeforeStreamStartAutomation({ event: createEvent(), workflows: [workflow] });

    expect(result.providerRequestOptions).toEqual({
      chat_template_kwargs: { glossary: [{ source: "cat", target: "neko" }] },
    });
  });

  it("rejects incomplete required structured input rows before applying workflow patches", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.incomplete-structured-input"),
      name: "incomplete structured input",
      enabled: true,
      execution_priority: 100,
      inputs: {
        glossary: {
          type: "rows",
          label: "Glossary",
          columns: [
            { name: "source", label: "Source", required: true },
            { name: "target", label: "Target", required: true },
          ],
          default: [{ source: "cat" }],
        },
      },
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.before_stream_start",
          steps: [{ type: "step.set.var", params: { name: "applied", value: true } }],
        },
      ],
    };

    await expect(applyBeforeStreamStartAutomation({ event: createEvent(), workflows: [workflow] })).rejects.toThrow(
      "incomplete required row",
    );
  });
});
