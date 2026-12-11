import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { applyStepPatch, executeStep } from "./executor";
import type { StepInput } from "./types";

const input: StepInput = {
  workflow: {
    id: buildWorkflowId("trigger.chat.before_stream_start.test.workflow"),
    name: "test workflow",
    run_id: trustedWorkflowRunId("run-test-1"),
    trigger: "trigger.chat.before_stream_start",
  },
  event: {
    chat: { selected_model: "gpt-4o-mini", chat_params: {}, chat_prompt_config: { history_message_count: 3 } },
    request: {
      messages: [],
      assistant_message_id: "a1",
      regenerating_source_message_id: null,
      continuation_source_message_id: null,
      has_initial_content: false,
    },
  },
  vars: {},
  step_result: null,
  runtime: {
    now: "2026-02-23T00:00:00Z",
    timeout_ms: trustedDurationMilliseconds(1000),
    max_tokens_budget: 2048,
    llm_call_budget: 3,
  },
};

describe("provider option workflow step", () => {
  it("passes declared provider option values through unchanged", async () => {
    const output = await executeStep(
      {
        type: "step.set.provider_options",
        params: {
          chat_template_kwargs: {
            custom_mode: "Quick",
            context_blocks: ["software UI", "product terminology"],
            glossary: [
              { source: "dashboard", target: "admin panel" },
              { source: "project", target: "project" },
            ],
          },
        },
      },
      input,
    );
    const next = applyStepPatch(input, output);

    expect(next.event.request).toMatchObject({
      provider_request_options: {
        chat_template_kwargs: {
          custom_mode: "Quick",
          context_blocks: ["software UI", "product terminology"],
          glossary: [
            { source: "dashboard", target: "admin panel" },
            { source: "project", target: "project" },
          ],
        },
      },
    });
    expect(next.event.chat).not.toHaveProperty("chat_prompt_config.system_prompt");
  });
});
