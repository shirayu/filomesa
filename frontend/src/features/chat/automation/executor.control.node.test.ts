import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { executeStep } from "./executor";
import { createAutomationGuardStore } from "./guards";
import { createAutomationStreamControlStore } from "./streamControl";
import type { StepInput } from "./types";

let guardStore = createAutomationGuardStore();
let streamControlStore = createAutomationStreamControlStore();
const createExecutionContext = (workflowStepTypes: readonly string[]) => ({
  workflowStepTypes,
  guardStore,
  streamControlStore,
});

const createStepInput = (): StepInput => {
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
        assistant_message_id: buildMessageId("a1"),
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
};

describe("executeStep control and guard steps", () => {
  beforeEach(() => {
    guardStore = createAutomationGuardStore();
    streamControlStore = createAutomationStreamControlStore();
  });

  it("returns stop_workflow control for step.control.stop_workflow", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.control.stop_workflow",
        },
        input,
      ),
    ).resolves.toEqual({
      patch: {},
      result: null,
      control: "stop_workflow",
    });
  });

  it("pauses generation when stream control is available", async () => {
    const input = createStepInput();
    const pause = vi.fn();

    streamControlStore.register(buildMessageId("a1"), {
      pause,
      resume: vi.fn(),
      isPaused: () => false,
    });

    await expect(
      executeStep(
        {
          type: "step.control.pause_generation",
        },
        input,
        createExecutionContext(["step.guard.max_runs", "step.control.pause_generation"]),
      ),
    ).resolves.toEqual({
      patch: {},
      result: { paused: true },
      control: "continue",
    });
    expect(pause).toHaveBeenCalledTimes(1);
  });

  it("fails pause_generation when guard.max_runs is missing from the workflow", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.control.pause_generation",
        },
        input,
        createExecutionContext(["step.control.pause_generation"]),
      ),
    ).rejects.toThrow(
      "step.control.pause_generation and step.control.resume_generation require step.guard.max_runs in the same workflow",
    );
  });

  it("resumes generation and blocks future re-evaluation for the same run", async () => {
    const input = createStepInput();
    const resume = vi.fn();

    streamControlStore.register(buildMessageId("a1"), {
      pause: vi.fn(),
      resume,
      isPaused: () => true,
    });

    await expect(
      executeStep(
        {
          type: "step.control.resume_generation",
        },
        input,
        createExecutionContext(["step.guard.max_runs", "step.control.resume_generation"]),
      ),
    ).resolves.toEqual({
      patch: {},
      result: { resumed: true },
      control: "continue",
    });
    expect(resume).toHaveBeenCalledTimes(1);
    expect(streamControlStore.isResumeBlocked(input.workflow.id, input.workflow.run_id)).toBe(true);
  });

  it("targets the controller resolved from assistant_message_id", async () => {
    const input = createStepInput();
    const pauseA1 = vi.fn();
    const pauseA2 = vi.fn();

    streamControlStore.register(buildMessageId("a1"), {
      pause: pauseA1,
      resume: vi.fn(),
      isPaused: () => false,
    });
    streamControlStore.register(buildMessageId("a2"), {
      pause: pauseA2,
      resume: vi.fn(),
      isPaused: () => false,
    });

    await executeStep(
      {
        type: "step.control.pause_generation",
      },
      input,
      createExecutionContext(["step.guard.max_runs", "step.control.pause_generation"]),
    );

    expect(pauseA1).toHaveBeenCalledTimes(1);
    expect(pauseA2).not.toHaveBeenCalled();
  });

  it("executes step.guard.max_runs and stops after exceeding the limit", async () => {
    const input = createStepInput();

    const first = await executeStep(
      {
        type: "step.guard.max_runs",
        params: {
          max_runs: 2,
        },
      },
      input,
      createExecutionContext(["step.guard.max_runs"]),
    );
    const second = await executeStep(
      {
        type: "step.guard.max_runs",
        params: {
          max_runs: 2,
        },
      },
      input,
      createExecutionContext(["step.guard.max_runs"]),
    );
    const third = await executeStep(
      {
        type: "step.guard.max_runs",
        params: {
          max_runs: 2,
        },
      },
      input,
      createExecutionContext(["step.guard.max_runs"]),
    );

    expect(first).toEqual({
      patch: {},
      result: { allowed: true, control: "continue" },
      control: "continue",
    });
    expect(second).toEqual({
      patch: {},
      result: { allowed: true, control: "continue" },
      control: "continue",
    });
    expect(third).toEqual({
      patch: {},
      result: { allowed: false, control: "stop_workflow" },
      control: "stop_workflow",
    });
  });

  it("fails step.guard.max_runs when max_runs is not positive", async () => {
    const input = createStepInput();

    await expect(
      executeStep(
        {
          type: "step.guard.max_runs",
          params: {
            max_runs: 0,
          },
        },
        input,
        createExecutionContext(["step.guard.max_runs"]),
      ),
    ).rejects.toThrow("step.guard.max_runs requires positive integer 'max_runs'");
  });
});
