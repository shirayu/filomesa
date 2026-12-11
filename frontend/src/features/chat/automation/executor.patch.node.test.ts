import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { applyStepPatch } from "./executor";
import { assertJsonObject } from "./executor.shared";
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

describe("applyStepPatch", () => {
  it("skips chat_params merge when patch.chat_params is null", () => {
    const input = createStepInput();
    const next = applyStepPatch(input, {
      patch: { chat_params: null },
      result: null,
      control: "continue",
    });
    expect(next.event.chat).toEqual(input.event.chat);
  });

  it("skips chat_prompt_config merge when patch.chat_prompt_config is null", () => {
    const input = createStepInput();
    const next = applyStepPatch(input, {
      patch: { chat_prompt_config: null },
      result: null,
      control: "continue",
    });
    expect(next.event.chat).toEqual(input.event.chat);
  });

  it("applies chat_params patch and merges with existing values", () => {
    const input = createStepInput();
    const next = applyStepPatch(input, {
      patch: { chat_params: { temperature: 0.2 } },
      result: null,
      control: "continue",
    });
    expect(next.event.chat).toMatchObject({
      chat_params: { temperature: 0.2, top_p: 1 },
    });
  });

  it("applies chat_prompt_config patch and merges with existing values", () => {
    const input = createStepInput();
    const next = applyStepPatch(input, {
      patch: { chat_prompt_config: { manual_prompt_template: { before_user: "=>" } } },
      result: null,
      control: "continue",
    });
    expect(next.event.chat).toMatchObject({
      chat_prompt_config: {
        history_message_count: 3,
        manual_prompt_template: { before_user: "=>" },
      },
    });
  });

  it("skips request_messages merge when patch.request_messages is null", () => {
    const input = createStepInput();
    const next = applyStepPatch(input, {
      patch: { request_messages: null },
      result: null,
      control: "continue",
    });
    expect(next.event.request).toEqual(input.event.request);
  });

  it("appends request_messages from patch", () => {
    const input = createStepInput();
    const next = applyStepPatch(input, {
      patch: { request_messages: [{ role: "system", text_content: "Be concise." }] },
      result: null,
      control: "continue",
    });
    expect(next.event.request).toMatchObject({
      messages: [{ role: "system", text_content: "Be concise." }],
    });
  });

  it("replaces request_messages when internal mode is replace", () => {
    const baseInput = createStepInput();
    const baseRequest = assertJsonObject(baseInput.event.request, "event.request");
    const input = createStepInput({
      event: {
        ...baseInput.event,
        request: {
          ...baseRequest,
          messages: [{ role: "user", text_content: "keep?" }],
        },
      },
    });
    const next = applyStepPatch(input, {
      patch: { request_messages: [{ role: "assistant", text_content: "replace" }] },
      result: null,
      control: "continue",
      internal: { request_messages_mode: "replace" },
    });
    expect(next.event.request).toMatchObject({
      messages: [{ role: "assistant", text_content: "replace" }],
    });
  });

  it("wraps non-object result in { value } for step_result", () => {
    const input = createStepInput();
    const next = applyStepPatch(input, {
      patch: {},
      result: "hello",
      control: "continue",
    });
    expect(next.step_result).toEqual({ value: "hello" });
  });
});
