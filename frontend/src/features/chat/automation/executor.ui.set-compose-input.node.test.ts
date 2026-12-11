import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { executeStep } from "./executor";
import type { StepInput } from "./types";

const createStepInput = (overrides?: Partial<StepInput>): StepInput => ({
  workflow: {
    id: buildWorkflowId("workflow.ui.test"),
    name: "ui test workflow",
    run_id: trustedWorkflowRunId("run-ui-test-1"),
    trigger: "trigger.chat.session_opened",
  },
  event: {
    chat: {
      session_id: null,
      is_temp_session: true,
      open_reason: "new_temp_chat",
    },
  },
  vars: {},
  step_result: null,
  runtime: {
    now: "2026-04-10T00:00:00Z",
    timeout_ms: trustedDurationMilliseconds(1000),
    max_tokens_budget: 2048,
    llm_call_budget: 1,
  },
  ...overrides,
});

describe("executeSetComposeInputStep", () => {
  it("returns composerAction with text_template", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.ui.set_compose_input",
        params: { text_template: "Hello world" },
      },
      input,
    );

    expect(output.composerAction).toEqual({ text: "Hello world" });
    expect(output.result).toEqual({ text: "Hello world" });
  });

  it("fails when text_template is empty", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.set_compose_input",
          params: { text_template: "   " },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.set_compose_input requires non-empty 'text_template'");
  });

  it("fails when text_template is missing", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.set_compose_input",
          params: {},
        },
        input,
      ),
    ).rejects.toThrow("step.ui.set_compose_input requires non-empty 'text_template'");
  });
});
