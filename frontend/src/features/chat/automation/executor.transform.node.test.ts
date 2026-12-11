import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { executeStep } from "./executor";
import type { StepInput } from "./types";

const createStepInput = (overrides?: Partial<StepInput>): StepInput => ({
  workflow: {
    id: buildWorkflowId("workflow.transform.test"),
    name: "transform test workflow",
    run_id: trustedWorkflowRunId("run-transform-test-1"),
    trigger: "trigger.chat.before_stream_start",
  },
  event: {
    chat: {
      selected_model: "gpt-4o-mini",
      chat_params: { temperature: 0.7, top_p: 1 },
      chat_prompt_config: { history_message_count: 3 },
    },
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
    now: "2026-06-18T00:00:00Z",
    timeout_ms: trustedDurationMilliseconds(1000),
    max_tokens_budget: 2048,
    llm_call_budget: 1,
  },
  ...overrides,
});

describe("step.transform.text edge cases", () => {
  it("regex_extract with group 0 returns full match", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.transform.text",
        params: {
          input: "version=1.2.3",
          operations: [{ type: "regex_extract", pattern: "\\d+\\.\\d+\\.\\d+", group: 0 }],
        },
      },
      input,
    );

    expect(output.result).toEqual({ text: "1.2.3" });
  });

  it("regex_extract with capture group returns matched group", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.transform.text",
        params: {
          input: "name=Alice",
          operations: [{ type: "regex_extract", pattern: "name=(\\w+)", group: 1 }],
        },
      },
      input,
    );

    expect(output.result).toEqual({ text: "Alice" });
  });

  it("regex_extract throws when no match and no fallback", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello world",
            operations: [{ type: "regex_extract", pattern: "\\d+" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text regex_extract did not match and has no fallback");
  });

  it("regex_extract rejects non-integer group value", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: [{ type: "regex_extract", pattern: "(\\w+)", group: 1.5 }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text regex_extract group must be a non-negative integer");
  });

  it("regex_extract rejects negative group value", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: [{ type: "regex_extract", pattern: "(\\w+)", group: -1 }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text regex_extract group must be a non-negative integer");
  });

  it("regex_replace with global flag replaces all occurrences", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.transform.text",
        params: {
          input: "a b a b",
          operations: [{ type: "regex_replace", pattern: "a", flags: "g", replacement: "x" }],
        },
      },
      input,
    );

    expect(output.result).toEqual({ text: "x b x b" });
  });

  it("regex_replace rejects missing replacement", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: [{ type: "regex_replace", pattern: "hello" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text regex_replace requires string 'replacement'");
  });

  it("regex_replace rejects invalid flags", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: [{ type: "regex_replace", pattern: "hello", flags: "z", replacement: "world" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("flags are invalid");
  });

  it("regex_replace rejects non-string flags", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: [{ type: "regex_replace", pattern: "hello", flags: 42, replacement: "world" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("flags must be a string");
  });

  it("rejects unknown operation type", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: [{ type: "unknown_op" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text operation type is unsupported");
  });

  it("rejects non-object operation in operations array", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: ["not_an_object"],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text operations must contain objects");
  });

  it("rejects operation missing type field", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: [{ pattern: "hello" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text operation requires 'type'");
  });

  it("rejects empty operations array", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: { input: "hello", operations: [] },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text requires non-empty 'operations'");
  });

  it("rejects empty input string", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: { input: "", operations: [{ type: "take_prefix", max_chars: 3 }] },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text requires non-empty 'input'");
  });

  it("take_prefix rejects non-positive max_chars", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: [{ type: "take_prefix", max_chars: 0 }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text take_prefix requires positive integer 'max_chars'");
  });

  it("rejects invalid regex pattern", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "hello",
            operations: [{ type: "regex_extract", pattern: "[invalid" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("regex is invalid");
  });
});

describe("step.transform.text_list edge cases", () => {
  it("splits lines and applies max_items", async () => {
    const input = createStepInput({ vars: { suggestion_count: 2 } });

    const output = await executeStep(
      {
        type: "step.transform.text_list",
        params: {
          input: " First\r\n\nSecond\nThird\rFourth ",
          split: "lines",
          trim: true,
          drop_empty: true,
          max_items: "{{vars.suggestion_count}}",
        },
      },
      input,
    );

    expect(output.result).toEqual({ items: ["First", "Second"] });
  });

  it("rejects when no items remain", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text_list",
          params: { input: "\n \r\n", split: "lines", trim: true, drop_empty: true },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text_list produced no items");
  });

  it("preserves empty lines when drop_empty=false", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.transform.text_list",
        params: { input: "a\n\nb", split: "lines", drop_empty: false },
      },
      input,
    );

    expect(output.result).toEqual({ items: ["a", "", "b"] });
  });

  it("preserves whitespace when trim=false", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.transform.text_list",
        params: { input: "  a  \n  b  ", split: "lines", trim: false, drop_empty: false },
      },
      input,
    );

    expect(output.result).toEqual({ items: ["  a  ", "  b  "] });
  });

  it("rejects non-'lines' split value", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text_list",
          params: { input: "hello world", split: "words" },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text_list requires split='lines'");
  });

  it("rejects non-positive max_items", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text_list",
          params: { input: "a\nb", split: "lines", max_items: 0 },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text_list max_items must be a positive integer");
  });

  it("rejects non-integer max_items", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text_list",
          params: { input: "a\nb", split: "lines", max_items: 1.5 },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text_list max_items must be a positive integer");
  });
});
