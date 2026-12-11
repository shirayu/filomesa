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

describe("show_interaction — selection", () => {
  it("executes selection/button_group with options", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "language-picker",
          interaction_kind: "selection",
          component: "button_group",
          label: "Choose language",
          options: [
            { label: "Japanese", value: "ja" },
            { label: "English", value: "en" },
          ],
        },
      },
      input,
    );

    expect(output.interaction).toEqual({
      interaction_id: "language-picker",
      interaction_kind: "selection",
      component: "button_group",
      label: "Choose language",
      options: [
        { label: "Japanese", value: "ja" },
        { label: "English", value: "en" },
      ],
      disabled: false,
      payload: null,
      display: null,
    });
  });

  it("preserves clear_on_action=false in interaction metadata", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "reply-suggestions",
          interaction_kind: "selection",
          component: "button_group",
          label: "Reply suggestions",
          clear_on_action: false,
          options: [{ label: "Tell me more", value: "Tell me more" }],
        },
      },
      input,
    );

    expect(output.interaction).toEqual({
      interaction_id: "reply-suggestions",
      interaction_kind: "selection",
      component: "button_group",
      label: "Reply suggestions",
      clear_on_action: false,
      options: [{ label: "Tell me more", value: "Tell me more" }],
      disabled: false,
      payload: null,
      display: null,
    });
  });

  it("executes selection/button_group with options_from string array", async () => {
    const input = createStepInput({ vars: { suggestions: ["Tell me more", "Show an example"] } });

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "reply-suggestions",
          interaction_kind: "selection",
          component: "button_group",
          label: "Reply suggestions",
          options_from: { var: "vars.suggestions" },
        },
      },
      input,
    );

    expect(output.interaction?.options).toEqual([
      { label: "Tell me more", value: "Tell me more" },
      { label: "Show an example", value: "Show an example" },
    ]);
  });

  it("executes selection/button_group with options_from option objects", async () => {
    const input = createStepInput({
      vars: { choices: [{ label: "Japanese", value: "ja" }] },
    });

    const output = await executeStep(
      {
        type: "step.ui.show_interaction",
        params: {
          interaction_id: "language-picker",
          interaction_kind: "selection",
          component: "button_group",
          label: "Choose language",
          options_from: { var: "vars.choices" },
        },
      },
      input,
    );

    expect(output.interaction?.options).toEqual([{ label: "Japanese", value: "ja" }]);
  });

  it("fails when selection is missing options", async () => {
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
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction 'selection' requires non-empty 'options' or 'options_from'");
  });

  it("fails when selection options is empty array", async () => {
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
            options: [],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction 'selection' requires non-empty 'options' or 'options_from'");
  });

  it("fails when options element is missing value", async () => {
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
            options: [{ label: "Only label" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction options[0] must have string 'label' and 'value'");
  });

  it("fails when options_from is not a record with var string", async () => {
    const input = createStepInput({ vars: { items: ["a"] } });

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "picker",
            interaction_kind: "selection",
            component: "button_group",
            label: "Pick",
            options_from: { path: "vars.items" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction options_from must be { var: string }");
  });

  it("fails when options_from string item is empty", async () => {
    const input = createStepInput({ vars: { items: [""] } });

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "picker",
            interaction_kind: "selection",
            component: "button_group",
            label: "Pick",
            options_from: { var: "vars.items" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction options[0] must not be empty");
  });

  it("fails when options_from object item has empty label", async () => {
    const input = createStepInput({ vars: { items: [{ label: "", value: "a" }] } });

    await expect(
      executeStep(
        {
          type: "step.ui.show_interaction",
          params: {
            interaction_id: "picker",
            interaction_kind: "selection",
            component: "button_group",
            label: "Pick",
            options_from: { var: "vars.items" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction options[0] label and value must not be empty");
  });

  it("fails when selection has both options and options_from", async () => {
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
            options_from: { var: "vars.options" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.ui.show_interaction 'selection' requires only one of 'options' or 'options_from'");
  });
});
