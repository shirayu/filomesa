import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { AutomationTemplatingError, resolveTemplateString, resolveTemplateValue } from "./templating";
import type { StepInput } from "./types";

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
      },
      request: {
        message_count: 2,
      },
    },
    vars: {
      mode: "strict",
      limit: 3,
    },
    inputs: { language: "ja" },
    step_result: {
      ok: true,
      score: 0.9,
      payload: {
        note: "hello",
      },
    },
    runtime: {
      now: "2026-02-23T00:00:00Z",
      timeout_ms: trustedDurationMilliseconds(1000),
      max_tokens_budget: 2048,
      llm_call_budget: 3,
    },
    ...overrides,
  };
};

describe("resolveTemplateString", () => {
  it("resolves references from event vars inputs and step_result", () => {
    const input = createStepInput();

    const resolved = resolveTemplateString(
      "model={{event.chat.selected_model}}, mode={{vars.mode}}, language={{inputs.language}}, ok={{step_result.ok}}",
      input,
    );

    expect(resolved).toBe("model=gpt-4o-mini, mode=strict, language=ja, ok=true");
  });
});

describe("resolveTemplateValue", () => {
  it("resolves recursively and keeps JSON type for whole expression", () => {
    const input = createStepInput();

    const resolved = resolveTemplateValue(
      {
        model: "{{event.chat.selected_model}}",
        retries: "{{vars.limit}}",
        nested: {
          status: "{{step_result.ok}}",
        },
        list: ["{{vars.mode}}", "{{step_result.payload}}", "prefix-{{event.request.message_count}}"],
      },
      input,
    );

    expect(resolved).toEqual({
      model: "gpt-4o-mini",
      retries: 3,
      nested: {
        status: true,
      },
      list: ["strict", { note: "hello" }, "prefix-2"],
    });
  });

  it("keeps structured workflow input rows as an array for a whole expression", () => {
    const rows = [{ source: "cat", target: "neko" }];
    const input = createStepInput({ inputs: { glossary: rows } });

    expect(resolveTemplateValue("{{ inputs.glossary }}", input)).toEqual(rows);
  });

  it("rejects unknown top-level namespace", () => {
    const input = createStepInput();

    expect(() => resolveTemplateValue("{{runtime.now}}", input)).toThrowError(AutomationTemplatingError);
    try {
      resolveTemplateValue("{{runtime.now}}", input);
    } catch (error) {
      if (!(error instanceof AutomationTemplatingError)) throw error;
      const templatingError = error;
      expect(templatingError.errorResponse.error_code).toBe("error.validation.fieldInvalid");
      expect(templatingError.errorResponse.category).toBe("validation");
      expect(templatingError.errorResponse.context?.namespace).toBe("runtime");
    }
  });

  it("rejects unresolved path", () => {
    const input = createStepInput({ step_result: null });

    expect(() => resolveTemplateValue("{{step_result.score}}", input)).toThrowError(AutomationTemplatingError);
  });

  it("rejects resolved string exceeding 10,000 characters", () => {
    const largeValue = "x".repeat(10_001);
    const input = createStepInput({ vars: { big: largeValue } });

    expect(() => resolveTemplateValue("{{vars.big}}", input)).toThrowError(AutomationTemplatingError);
    try {
      resolveTemplateValue("{{vars.big}}", input);
    } catch (error) {
      if (!(error instanceof AutomationTemplatingError)) throw error;
      const templatingError = error;
      expect(templatingError.errorResponse.context?.max_length).toBe(10_000);
      expect(templatingError.errorResponse.context?.actual_length).toBe(10_001);
    }
  });

  it("accepts resolved string at exactly 10,000 characters", () => {
    const exactValue = "x".repeat(10_000);
    const input = createStepInput({ vars: { big: exactValue } });

    expect(() => resolveTemplateValue("{{vars.big}}", input)).not.toThrow();
  });

  it("resolves positive array index", () => {
    const input = createStepInput({
      event: {
        request: {
          messages: [
            { role: "user", text_content: "hello" },
            { role: "assistant", text_content: "hi" },
          ],
        },
      },
    });
    expect(resolveTemplateValue("{{event.request.messages[0].text_content}}", input)).toBe("hello");
  });

  it("resolves negative array index from end", () => {
    const input = createStepInput({
      event: {
        request: {
          messages: [
            { role: "user", text_content: "hello" },
            { role: "assistant", text_content: "hi" },
          ],
        },
      },
    });
    expect(resolveTemplateValue("{{event.request.messages[-1].text_content}}", input)).toBe("hi");
  });

  it("resolves -1 as last element", () => {
    const input = createStepInput({
      event: {
        request: {
          messages: [
            { role: "user", text_content: "first" },
            { role: "user", text_content: "last" },
          ],
        },
      },
    });
    expect(resolveTemplateValue("{{event.request.messages[-1].text_content}}", input)).toBe("last");
  });

  it("throws for out-of-bounds array index", () => {
    const input = createStepInput({
      event: { request: { messages: [{ role: "user", text_content: "only" }] } },
    });
    expect(() => resolveTemplateValue("{{event.request.messages[5].text_content}}", input)).toThrowError(
      AutomationTemplatingError,
    );
  });

  it("throws for array index on non-array", () => {
    const input = createStepInput();
    expect(() => resolveTemplateValue("{{event.chat[-1]}}", input)).toThrowError(AutomationTemplatingError);
  });
});
