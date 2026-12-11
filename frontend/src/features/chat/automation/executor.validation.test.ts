import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { executeStep, resetLlmTaskBudgets } from "./executor";
import type { StepInput } from "./types";

vi.mock("./templating", async (importOriginal) => {
  const original = await importOriginal<typeof import("./templating")>();
  return {
    ...original,
    resolveTemplateValue: vi.fn((value, input) => original.resolveTemplateValue(value, input)),
  };
});

const createStepInput = (overrides?: Partial<StepInput>): StepInput => {
  return {
    workflow: {
      id: buildWorkflowId("trigger.chat.before_stream_start.test.workflow"),
      name: "test workflow",
      run_id: trustedWorkflowRunId("run-test-1"),
      trigger: "trigger.chat.before_stream_start",
    },
    event: {
      chat: {
        selected_model: "gpt-4o-mini",
        chat_params: {
          temperature: 0.7,
          top_p: 1,
        },
        chat_prompt_config: {
          history_message_count: 3,
        },
      },
      request: {
        messages: [],
        assistant_message_id: "a1",
        regenerating_source_message_id: null,
        continuation_source_message_id: null,
        has_initial_content: false,
      },
    },
    vars: {
      mode: "strict",
    },
    step_result: null,
    runtime: {
      now: "2026-02-23T00:00:00Z",
      timeout_ms: trustedDurationMilliseconds(1000),
      max_tokens_budget: 2048,
      llm_call_budget: 3,
    },
    ...overrides,
  };
};

describe("executeStep - validation errors", () => {
  beforeEach(() => {
    resetLlmTaskBudgets();
  });

  it("rejects when step params is not an object", async () => {
    const input = createStepInput();
    await expect(
      executeStep(
        {
          type: "step.set.chat_params",
          params: ["not-an-object"],
        },
        input,
      ),
    ).rejects.toThrow("step params must be an object");
  });

  it("rejects when step params resolves to a non-object", async () => {
    const input = createStepInput();
    const { resolveTemplateValue } = await import("./templating");
    vi.mocked(resolveTemplateValue).mockReturnValueOnce("not-an-object");

    await expect(
      executeStep(
        {
          type: "step.set.chat_params",
          params: {},
        },
        input,
      ),
    ).rejects.toThrow("step params must resolve to object");
  });

  it("rejects step.set.system with non-string content_template", async () => {
    const input = createStepInput();
    await expect(
      executeStep(
        {
          type: "step.set.system",
          params: {
            content_template: 123,
          },
        },
        input,
      ),
    ).rejects.toThrow("step.set.system requires string 'content_template'");
  });

  it("rejects step.set.system with empty content_template", async () => {
    const input = createStepInput();
    await expect(
      executeStep(
        {
          type: "step.set.system",
          params: {
            content_template: "   ",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.set.system content_template must not be empty");
  });

  it("rejects step.set.var with empty name", async () => {
    const input = createStepInput();
    await expect(
      executeStep(
        {
          type: "step.set.var",
          params: {
            name: "",
            value: "val",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.set.var requires non-empty 'name'");
  });

  it("rejects step.set.var when both value and from are missing or present", async () => {
    const input = createStepInput();
    await expect(
      executeStep(
        {
          type: "step.set.var",
          params: {
            name: "v",
            value: "val",
            from: { var: "vars.mode" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.set.var requires exactly one of 'value' or 'from'");

    await expect(
      executeStep(
        {
          type: "step.set.var",
          params: {
            name: "v",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.set.var requires exactly one of 'value' or 'from'");
  });

  it("rejects step.set.var when from structure is invalid", async () => {
    const input = createStepInput();
    await expect(
      executeStep(
        {
          type: "step.set.var",
          params: {
            name: "v",
            from: "not-an-object",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.set.var 'from' must be { var: string }");
  });

  it("rejects step.set.var when from.var path is invalid or unresolvable", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.set.var",
          params: {
            name: "v",
            from: { var: "invalid..path" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.set.var from.var path is invalid");

    await expect(
      executeStep(
        {
          type: "step.set.var",
          params: {
            name: "v",
            from: { var: "window.location" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.set.var from.var namespace is not allowed");

    await expect(
      executeStep(
        {
          type: "step.set.var",
          params: {
            name: "v",
            from: { var: "vars.nonexistent" },
          },
        },
        input,
      ),
    ).rejects.toThrow("step.set.var from.var path could not be resolved");
  });

  it("rejects step.guard.max_runs with non-numeric max_runs", async () => {
    const input = createStepInput();
    await expect(
      executeStep(
        {
          type: "step.guard.max_runs",
          params: {
            max_runs: "5",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.guard.max_runs requires numeric 'max_runs'");
  });
});
