import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { executeStep, resetLlmTaskBudgets } from "./executor";
import { createAutomationGuardStore } from "./guards";
import { createAutomationStreamControlStore } from "./streamControl";
import type { StepInput } from "./types";

const createStepInput = (): StepInput => ({
  workflow: {
    id: buildWorkflowId("test-workflow"),
    name: "test workflow",
    run_id: trustedWorkflowRunId("run-1"),
    trigger: "trigger.chat.before_stream_start",
  },
  event: {
    chat: {
      selected_model: "gpt-4o-mini",
      chat_params: { temperature: 0.7 },
      chat_prompt_config: {},
    },
    request: {
      messages: [],
      assistant_message_id: "a1",
      regenerating_source_message_id: null,
      continuation_source_message_id: null,
      has_initial_content: false,
    },
  },
  vars: { mode: "strict" },
  step_result: null,
  runtime: {
    now: "2026-02-23T00:00:00Z",
    timeout_ms: trustedDurationMilliseconds(1000),
    max_tokens_budget: 2048,
    llm_call_budget: 3,
  },
});

let guardStore = createAutomationGuardStore();
const createExecutionContext = () => ({
  guardStore,
  streamControlStore: createAutomationStreamControlStore(),
});

describe("step.extract.json_path", () => {
  beforeEach(() => {
    resetLlmTaskBudgets();
    vi.useRealTimers();
  });

  it("extracts a nested value by dot path", async () => {
    const input = createStepInput();
    const output = await executeStep(
      { type: "step.extract.json_path", params: { input: { chat: { model: "gpt-4o" } }, path: "chat.model" } },
      input,
    );
    expect(output.result).toEqual({ value: "gpt-4o" });
    expect(output.control).toBe("continue");
  });

  it("extracts via template-resolved input", async () => {
    const input = createStepInput();
    const output = await executeStep(
      { type: "step.extract.json_path", params: { input: "{{event.chat}}", path: "selected_model" } },
      input,
    );
    expect(output.result).toEqual({ value: "gpt-4o-mini" });
  });

  it("throws when path segment is not found", async () => {
    const input = createStepInput();
    await expect(
      executeStep({ type: "step.extract.json_path", params: { input: { a: 1 }, path: "b" } }, input),
    ).rejects.toThrow("step.extract.json_path path could not be resolved");
  });

  it("throws when path is empty", async () => {
    const input = createStepInput();
    await expect(
      executeStep({ type: "step.extract.json_path", params: { input: {}, path: "" } }, input),
    ).rejects.toThrow("step.extract.json_path requires non-empty 'path'");
  });

  it("throws when path contains empty segment", async () => {
    const input = createStepInput();
    await expect(
      executeStep({ type: "step.extract.json_path", params: { input: {}, path: "a..b" } }, input),
    ).rejects.toThrow("step.extract.json_path 'path' must not contain empty segments");
  });
});

describe("step.guard.cooldown", () => {
  beforeEach(() => {
    resetLlmTaskBudgets();
    guardStore = createAutomationGuardStore();
    vi.useRealTimers();
  });

  it("allows first activation", async () => {
    const input = createStepInput();
    const output = await executeStep(
      { type: "step.guard.cooldown", params: { cooldown_ms: 1000 } },
      input,
      createExecutionContext(),
    );
    expect(output.result).toEqual({ allowed: true, control: "continue" });
    expect(output.control).toBe("continue");
  });

  it("requires a runtime-owned store instead of using a shared fallback", async () => {
    await expect(
      executeStep({ type: "step.guard.cooldown", params: { cooldown_ms: 1000 } }, createStepInput()),
    ).rejects.toThrow("automation step execution requires runtime-owned stores");
  });

  it("blocks second activation within cooldown window", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);
    const input = createStepInput();
    await executeStep({ type: "step.guard.cooldown", params: { cooldown_ms: 1000 } }, input, createExecutionContext());
    vi.setSystemTime(500);
    const output = await executeStep(
      { type: "step.guard.cooldown", params: { cooldown_ms: 1000 } },
      input,
      createExecutionContext(),
    );
    expect(output.result).toEqual({ allowed: false, control: "stop_workflow" });
    expect(output.control).toBe("stop_workflow");
  });

  it("allows activation after cooldown expires", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);
    const input = createStepInput();
    await executeStep({ type: "step.guard.cooldown", params: { cooldown_ms: 1000 } }, input, createExecutionContext());
    vi.setSystemTime(1000);
    const output = await executeStep(
      { type: "step.guard.cooldown", params: { cooldown_ms: 1000 } },
      input,
      createExecutionContext(),
    );
    expect(output.result).toEqual({ allowed: true, control: "continue" });
  });

  it("throws when cooldown_ms is not a positive integer", async () => {
    const input = createStepInput();
    await expect(
      executeStep({ type: "step.guard.cooldown", params: { cooldown_ms: "1000" } }, input, createExecutionContext()),
    ).rejects.toThrow("step.guard.cooldown requires positive integer 'cooldown_ms'");
    await expect(
      executeStep({ type: "step.guard.cooldown", params: { cooldown_ms: 1.5 } }, input, createExecutionContext()),
    ).rejects.toThrow("step.guard.cooldown requires positive integer 'cooldown_ms'");
    await expect(
      executeStep({ type: "step.guard.cooldown", params: { cooldown_ms: 0 } }, input, createExecutionContext()),
    ).rejects.toThrow("step.guard.cooldown requires positive integer 'cooldown_ms'");
  });
});

describe("step.notify.user", () => {
  beforeEach(() => {
    resetLlmTaskBudgets();
    vi.useRealTimers();
  });

  it("returns displayed=true with notification descriptor", async () => {
    const input = createStepInput();
    const output = await executeStep(
      { type: "step.notify.user", params: { level: "info", message_template: "Hello {{vars.mode}}" } },
      input,
    );
    expect(output.result).toEqual({ displayed: true });
    expect(output.control).toBe("continue");
    const notification = "notification" in output ? output.notification : undefined;
    expect(notification).toEqual({
      level: "info",
      message: "Hello strict",
    });
  });

  it("throws when level is invalid", async () => {
    const input = createStepInput();
    await expect(
      executeStep({ type: "step.notify.user", params: { level: "debug", message_template: "x" } }, input),
    ).rejects.toThrow("step.notify.user 'level' must be one of: info, warning, error");
  });

  it("throws when message_template is empty", async () => {
    const input = createStepInput();
    await expect(
      executeStep({ type: "step.notify.user", params: { level: "warning", message_template: "  " } }, input),
    ).rejects.toThrow("step.notify.user requires non-empty 'message_template'");
  });
});
