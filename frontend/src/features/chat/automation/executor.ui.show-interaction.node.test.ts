import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { applyStepPatch, executeStep } from "./executor";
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

describe("show_interaction — kinds", () => {
  it("exposes interaction metadata through step.ui.show_interaction", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "cta-1",
          interaction_kind: "action",
          component: "button",
          label: "Run",
          title: "Quick action",
          payload: { action: "rewrite_as_checklist" },
        },
      },
      input,
    );
    const next = applyStepPatch(input, output);

    expect(output.interaction).toEqual({
      interaction_id: "cta-1",
      interaction_kind: "action",
      component: "button",
      label: "Run",
      title: "Quick action",
      disabled: false,
      payload: { action: "rewrite_as_checklist" },
      display: null,
    });
    expect(next.step_result).toEqual({
      interaction_id: "cta-1",
      interaction_kind: "action",
      component: "button",
      label: "Run",
      title: "Quick action",
      disabled: false,
      payload: { action: "rewrite_as_checklist" },
      display: null,
    });
  });

  it("supports display notice interactions", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "notice-1",
          interaction_kind: "display",
          component: "notice",
          label: "Heads up",
          description: "Read only",
        },
      },
      input,
    );

    expect(output.interaction).toEqual({
      interaction_id: "notice-1",
      interaction_kind: "display",
      component: "notice",
      label: "Heads up",
      description: "Read only",
      disabled: false,
      payload: null,
      display: null,
    });
  });

  it("executes confirmation/button with destructive variant", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "confirm-delete",
          interaction_kind: "confirmation",
          component: "button",
          label: "Delete chat",
          variant: "destructive",
          description: "This action cannot be undone.",
          payload: { action: "confirm_delete" },
        },
      },
      input,
    );

    expect(output.interaction).toEqual({
      interaction_id: "confirm-delete",
      interaction_kind: "confirmation",
      component: "button",
      label: "Delete chat",
      variant: "destructive",
      description: "This action cannot be undone.",
      disabled: false,
      payload: { action: "confirm_delete" },
      display: null,
    });
  });

  it("executes input/text_input with placeholder", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "persona-input",
          interaction_kind: "input",
          component: "text_input",
          label: "Enter persona name",
          placeholder: "e.g. Socrates",
        },
      },
      input,
    );

    expect(output.interaction).toEqual({
      interaction_id: "persona-input",
      interaction_kind: "input",
      component: "text_input",
      label: "Enter persona name",
      placeholder: "e.g. Socrates",
      disabled: false,
      payload: null,
      display: null,
    });
  });

  it("applies template resolution to interaction params before execution", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "cta-{{event.chat.open_reason}}",
          interaction_kind: "action",
          component: "button",
          label: "Open {{event.chat.open_reason}}",
          title: "Reason {{event.chat.open_reason}}",
        },
      },
      input,
    );

    expect(output.interaction).toEqual({
      interaction_id: "cta-new_temp_chat",
      interaction_kind: "action",
      component: "button",
      label: "Open new_temp_chat",
      title: "Reason new_temp_chat",
      disabled: false,
      payload: null,
      display: null,
    });
  });

  it("resolves nested templates inside interaction payload", async () => {
    const input: StepInput = { ...createStepInput(), vars: { user_name: "Alice" } };

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "cta-1",
          interaction_kind: "action",
          component: "button",
          label: "Send",
          payload: { action: "rewrite_{{vars.user_name}}" },
        },
      },
      input,
    );

    expect(output.interaction?.payload).toEqual({ action: "rewrite_Alice" });
  });
});

describe("show_interaction — payload", () => {
  it("fails when interaction payload has unknown keys", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "cta-1",
            interaction_kind: "action",
            component: "button",
            label: "Run",
            payload: { source: "workflow" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction payload has unknown key: source");
  });

  it("fails when payload action is empty string", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "cta-1",
            interaction_kind: "action",
            component: "button",
            label: "Run",
            payload: { action: "  " },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction payload.action must be a non-empty string");
  });

  it("fails when payload is not an object", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "cta-1",
            interaction_kind: "action",
            component: "button",
            label: "Run",
            payload: "not-an-object",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction payload must be an object");
  });

  it("fails when selection has payload", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "picker",
            interaction_kind: "selection",
            component: "button_group",
            label: "Pick one",
            options: [{ label: "A", value: "a" }],
            payload: { action: "do_something" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction 'selection' does not support 'payload'");
  });

  it("fails when input has payload", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "text-1",
            interaction_kind: "input",
            component: "text_input",
            label: "Enter name",
            payload: { action: "do_something" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction 'input' does not support 'payload'");
  });
});

describe("show_interaction — validation", () => {
  it("fails when interaction_id is missing", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "  ",
            interaction_kind: "action",
            component: "button",
            label: "Run",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction requires non-empty 'interaction_id'");
  });

  it("fails when interaction_kind is invalid", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "cta-1",
            interaction_kind: "invalid",
            component: "button",
            label: "Run",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction requires valid 'interaction_kind'");
  });

  it("fails when variant has unsupported value", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "cta-1",
            interaction_kind: "action",
            component: "button",
            label: "Run",
            variant: "outline",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction 'variant' has unsupported value");
  });
});
