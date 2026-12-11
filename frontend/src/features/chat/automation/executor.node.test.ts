import { beforeEach, describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { AutomationExecutionError, applyStepPatch, executeStep, resetLlmTaskBudgets } from "./executor";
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

describe("executeStep", () => {
  beforeEach(() => {
    resetLlmTaskBudgets();
  });

  it("executes three supported steps sequentially and applies patches", async () => {
    let current = createStepInput();

    const output1 = await executeStep(
      {
        type: "step.set.chat_params",
        params: {
          patch: {
            temperature: 0.2,
            top_logprobs: 3,
          },
        },
      },
      current,
    );
    current = applyStepPatch(current, output1);

    const output2 = await executeStep(
      {
        type: "step.set.var",
        params: {
          name: "selected_model",
          value: "{{event.chat.selected_model}}",
        },
      },
      current,
    );
    current = applyStepPatch(current, output2);

    const output3 = await executeStep(
      {
        type: "step.set.chat_prompt_config",
        params: {
          patch: {
            history_message_count: 10,
            manual_prompt_template: {
              before_system: "model={{vars.selected_model}}",
            },
          },
        },
      },
      current,
    );
    current = applyStepPatch(current, output3);

    expect(current.event.chat).toEqual({
      selected_model: "gpt-4o-mini",
      chat_params: {
        temperature: 0.2,
        top_p: 1,
        top_logprobs: 3,
      },
      chat_prompt_config: {
        history_message_count: 10,
        manual_prompt_template: {
          before_system: "model=gpt-4o-mini",
        },
      },
    });
    expect(current.vars.selected_model).toBe("gpt-4o-mini");
    expect(current.step_result).toEqual({
      history_message_count: 10,
      manual_prompt_template: {
        before_system: "model=gpt-4o-mini",
      },
    });
  });

  it("resolves step.set.var from var reference", async () => {
    const input = createStepInput({
      step_result: {
        status: "ok",
      },
    });

    const output = await executeStep(
      {
        type: "step.set.var",
        params: {
          name: "status_value",
          from: {
            var: "step_result.status",
          },
        },
      },
      input,
    );
    const next = applyStepPatch(input, output);

    expect(next.vars.status_value).toBe("ok");
    expect(next.step_result).toEqual({ value: "ok" });
  });

  it("throws explicit error for unsupported step type", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.unknown",
        },
        input,
      ),
    ).rejects.toThrowError(AutomationExecutionError);
  });

  it("executes step.append.request_message and appends request patch", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.append.request_message",
        params: {
          role: "user",
          content_template: "mode={{vars.mode}}",
        },
      },
      input,
    );
    const next = applyStepPatch(input, output);

    expect(next.event.request).toEqual(
      expect.objectContaining({
        messages: [{ role: "user", text_content: "mode=strict", parts: [{ type: "text", text: "mode=strict" }] }],
      }),
    );
    expect(next.step_result).toEqual({
      role: "user",
      text_content: "mode=strict",
      parts: [{ type: "text", text: "mode=strict" }],
    });
  });

  it("executes step.set.system and patches system_prompt", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.set.system",
        params: {
          content_template: "respond in mode={{vars.mode}}",
        },
      },
      input,
    );
    const next = applyStepPatch(input, output);

    expect(next.event.chat).toMatchObject({
      chat_prompt_config: {
        history_message_count: 3,
        system_prompt: "respond in mode=strict",
      },
    });
    expect(next.step_result).toEqual({ value: "respond in mode=strict" });
  });

  it("executes step.set.system and overwrites existing system_prompt", async () => {
    const input = createStepInput({
      event: {
        chat: {
          selected_model: "gpt-4o-mini",
          chat_params: { temperature: 0.7, top_p: 1 },
          chat_prompt_config: {
            history_message_count: 3,
            system_prompt: "old system prompt",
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
    });

    const output = await executeStep(
      {
        type: "step.set.system",
        params: { content_template: "new system prompt" },
      },
      input,
    );
    const next = applyStepPatch(input, output);

    expect(next.event.chat).toMatchObject({
      chat_prompt_config: {
        history_message_count: 3,
        system_prompt: "new system prompt",
      },
    });
  });

  it("fails step.set.system when content_template is empty", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.set.system",
          params: { content_template: "   " },
        },
        input,
      ),
    ).rejects.toThrow("step.set.system content_template must not be empty");
  });

  it("fails step.set.system when content_template is not a string", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.set.system",
          params: { content_template: 42 },
        },
        input,
      ),
    ).rejects.toThrow("step.set.system requires string 'content_template'");
  });

  it("fails step.append.request_message when role is 'system'", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.append.request_message",
          params: {
            role: "system",
            content_template: "You are helpful.",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.append.request_message does not allow role='system'");
  });

  it("fails step.append.request_message when role is invalid", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.append.request_message",
          params: {
            role: "tool",
            content_template: "x",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.append.request_message requires valid 'role'");
  });

  it("fails step.append.request_message when content template cannot be resolved", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.append.request_message",
          params: {
            role: "user",
            content_template: "{{event.request.source.kind}}",
          },
        },
        input,
      ),
    ).rejects.toThrow("template reference could not be resolved");
  });

  it("fails step.append.request_message when content template is empty", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.append.request_message",
          params: {
            role: "user",
            content_template: "   ",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.append.request_message content_template must not be empty");
  });

  it("executes step.set.request_context and replaces request messages", async () => {
    const input = createStepInput({
      event: {
        chat: {
          selected_model: "gpt-4o-mini",
          chat_params: { temperature: 0.7, top_p: 1 },
          chat_prompt_config: { history_message_count: 3, system_prompt: "old" },
        },
        request: {
          messages: [{ role: "user", text_content: "before" }],
          assistant_message_id: "a1",
          regenerating_source_message_id: null,
          continuation_source_message_id: null,
          has_initial_content: false,
        },
      },
    });

    const output = await executeStep(
      {
        type: "step.set.request_context",
        params: {
          request_messages: [
            { role: "assistant", text_content: "replacement", parts: [{ type: "text", text: "replacement" }] },
          ],
          chat_params: { temperature: 0.2 },
          chat_prompt_config: { system_prompt: "new" },
        },
      },
      input,
    );
    const next = applyStepPatch(input, output);

    expect(next.event.request).toMatchObject({
      messages: [{ role: "assistant", text_content: "replacement" }],
    });
    expect(next.event.chat).toMatchObject({
      chat_params: { temperature: 0.2, top_p: 1 },
      chat_prompt_config: { history_message_count: 3, system_prompt: "new" },
    });
  });

  it("executes step.transform.text with sequential operations", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.transform.text",
        params: {
          input: "ticket=ABC-123",
          operations: [
            { type: "regex_replace", pattern: "^ticket=", replacement: "" },
            { type: "take_prefix", max_chars: 3 },
          ],
        },
      },
      input,
    );

    expect(output.result).toEqual({ text: "ABC" });
    expect(output.control).toBe("continue");
  });

  it("uses fallback for step.transform.text regex_extract when no match exists", async () => {
    const input = createStepInput();

    const output = await executeStep(
      {
        type: "step.transform.text",
        params: {
          input: "no-ticket",
          operations: [{ type: "regex_extract", pattern: "ticket=(\\w+)", group: 1, fallback: "missing" }],
        },
      },
      input,
    );

    expect(output.result).toEqual({ text: "missing" });
  });

  it("rejects dangerous regex patterns in step.transform.text", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "aaaa",
            operations: [{ type: "regex_extract", pattern: "(a+)+$" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text regex pattern is not allowed");
  });

  it("rejects alternation repeat patterns in step.transform.text", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "aaaa",
            operations: [{ type: "regex_extract", pattern: "(a|a)+" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text regex pattern is not allowed");
  });

  it("rejects backreference patterns in step.transform.text", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "aa",
            operations: [{ type: "regex_extract", pattern: "(.+)\\1" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text regex pattern is not allowed");
  });

  it("rejects backreference with quantifier in step.transform.text", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.transform.text",
          params: {
            input: "aa",
            operations: [{ type: "regex_extract", pattern: "(a)\\1+" }],
          },
        },
        input,
      ),
    ).rejects.toThrow("step.transform.text regex pattern is not allowed");
  });
});
