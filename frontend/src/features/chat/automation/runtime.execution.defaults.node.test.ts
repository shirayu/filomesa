import { describe, expect, it } from "vitest";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { createInitialStepInput } from "./runtime.execution";
import type { BeforeStreamStartTriggerEvent } from "./types";

describe("workflow runtime defaults", () => {
  it("uses the frontend-owned initial timeout and token budget", () => {
    const event: BeforeStreamStartTriggerEvent = {
      trigger: "trigger.chat.before_stream_start",
      event: {
        chat: {
          selected_model: trustedWireModelId("workflow-model"),
          conversation_model: trustedWireModelId("workflow-model"),
          chat_params: {},
          chat_prompt_config: null,
        },
        request: {
          messages: [],
          assistant_message_id: "assistant",
          regenerating_source_message_id: null,
          continuation_source_message_id: null,
          has_initial_content: false,
          source: { kind: "chat_input", message_id: null, mode: null },
        },
      },
    };
    const initialInput = createInitialStepInput(event);

    expect(initialInput.runtime.timeout_ms).toBe(10000);
    expect(initialInput.runtime.max_tokens_budget).toBe(8192);
  });
});
