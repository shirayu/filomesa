import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildWorkflowId, buildWorkflowRunId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWireModelId, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { buildStreamChunkReceivedTriggerEvent } from "./events";
import { executeStep } from "./executor";
import * as executorLlm from "./executor.llm";
import { assertJsonObject } from "./executor.shared";
import { createAutomationGuardStore } from "./guards";
import { createAutomationStreamControlStore } from "./streamControl";
import { createStreamAutomationRuntime } from "./streamRuntime";
import type { WorkflowDefinition } from "./types";

const createWorkflow = (): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId("11111111-1111-4111-8111-111111111111"),
  name: "stream workflow",
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
  events: [
    {
      id: "e1",
      trigger: "trigger.chat.stream_chunk_received",
      when: true,
      steps: [{ type: "step.guard.max_runs", params: { max_runs: 10 } }],
    },
  ],
});

const createEvent = (sequence: number, content: string) =>
  buildStreamChunkReceivedTriggerEvent({
    selectedModel: trustedWireModelId("gpt-4o-mini"),
    chatParams: { temperature: 0.3 },
    chatPromptConfig: null,
    assistantMessageId: buildMessageId("assistant-1"),
    sequence,
    contentDelta: content,
    reasoningDelta: null,
    accumulatedContent: content,
    accumulatedReasoning: "",
    finishReason: null,
  });

const RUN_1 = trustedWorkflowRunId("run-1");
const RUN_2 = trustedWorkflowRunId("run-2");

describe("stream automation runtime", () => {
  beforeEach(() => {
    executorLlm.resetLlmTaskBudgets();
  });

  it("skips execution after resume_generation marked the run as blocked", async () => {
    const executeWorkflowEvent = vi.fn();
    const workflow = createWorkflow();
    const streamControlStore = createAutomationStreamControlStore();
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent,
      streamControlStore,
    });

    streamControlStore.markResumeBlocked(workflow.id, RUN_1);

    await runtime.dispatch(createEvent(1, "A"));

    expect(executeWorkflowEvent).not.toHaveBeenCalled();
  });

  it("clears resume block on cleanup even when execution was skipped", async () => {
    const executeWorkflowEvent = vi.fn();
    const workflow = createWorkflow();
    const streamControlStore = createAutomationStreamControlStore();
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent,
      streamControlStore,
    });

    streamControlStore.markResumeBlocked(workflow.id, RUN_1);

    await runtime.dispatch(createEvent(1, "A"));
    runtime.cleanup();

    expect(streamControlStore.isResumeBlocked(workflow.id, RUN_1)).toBe(false);
  });

  it("preserves workflow and run IDs as a pair during cleanup", () => {
    const workflowId = buildWorkflowId("00000000-0000-4000-8000-000000000110");
    const runId = buildWorkflowRunId("run:with:colons");
    const workflow = { ...createWorkflow(), id: workflowId };
    const guardStore = createAutomationGuardStore();
    const clear = vi.spyOn(guardStore, "clear");
    const clearLlmTaskBudget = vi.spyOn(executorLlm, "clearLlmTaskBudget");
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId,
      workflows: [workflow],
      executeWorkflowEvent: vi.fn(),
      guardStore,
    });

    runtime.cleanup();

    expect(clear).toHaveBeenCalledExactlyOnceWith(workflowId, runId);
    expect(clearLlmTaskBudget).toHaveBeenCalledExactlyOnceWith(workflowId, runId);
  });

  it("re-evaluates when against updated vars for a buffered latest event", async () => {
    const workflow: WorkflowDefinition = {
      ...createWorkflow(),
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.stream_chunk_received",
          when: {
            or: [{ "==": [{ var: "event.stream.sequence" }, 1] }, { "==": [{ var: "vars.ready" }, true] }],
          },
          steps: [{ type: "step.set.var", params: { name: "ready", value: true } }],
        },
      ],
    };

    const executeWorkflowEvent = vi.fn().mockImplementation(async ({ event, state }) => ({
      debugTrace: [],
      state: {
        run_id: state?.run_id ?? RUN_1,
        vars:
          event.event.stream.sequence === 1
            ? { ready: true }
            : { ...(state?.vars ?? {}), observedSequence: event.event.stream.sequence },
        step_result: null,
      },
      interactions: [],
      composerActions: [],
      notifications: [],
    }));

    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent,
    });

    await runtime.dispatch(createEvent(1, "A"));
    await runtime.dispatch(createEvent(2, "B"));

    expect(executeWorkflowEvent).toHaveBeenCalledTimes(2);
    expect(executeWorkflowEvent.mock.calls[1]?.[0].event.event.stream.sequence).toBe(2);
  });

  it("dispatches matching events in workflow priority, workflow id, event id order", async () => {
    const workflow: WorkflowDefinition = {
      ...createWorkflow(),
      events: [
        {
          id: "z",
          trigger: "trigger.chat.stream_chunk_received",
          when: true,
          steps: [{ type: "step.set.var", params: { name: "seen", value: "z" } }],
        },
        {
          id: "a",
          trigger: "trigger.chat.stream_chunk_received",
          when: true,
          steps: [{ type: "step.set.var", params: { name: "seen", value: "a" } }],
        },
      ],
    };
    const executeWorkflowEvent = vi.fn().mockImplementation(async ({ workflowEvent, state }) => ({
      debugTrace: [],
      state: { run_id: state.run_id, vars: { eventId: workflowEvent.id }, step_result: null },
      interactions: [],
      composerActions: [],
      notifications: [],
    }));
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent,
    });

    await runtime.dispatch(createEvent(1, "A"));

    expect(executeWorkflowEvent.mock.calls.map((call) => call[0].workflowEvent.id)).toEqual(["a", "z"]);
  });

  it("returns stream interactions grouped by owner workflow id", async () => {
    const workflow = createWorkflow();
    const interaction = {
      interaction_id: "reply-suggestions",
      interaction_kind: "selection" as const,
      component: "button_group" as const,
      label: "Reply suggestions",
      options: [{ label: "OK", value: "OK" }],
      disabled: false,
    };
    const executeWorkflowEvent = vi.fn().mockImplementation(async ({ state }) => ({
      debugTrace: [],
      state: { run_id: state.run_id, vars: {}, step_result: null },
      interactions: [interaction],
      composerActions: [],
      notifications: [],
    }));
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent,
    });

    const result = await runtime.dispatch(createEvent(1, "A"));

    expect(result.interactionStates).toEqual([{ workflow_id: workflow.id, interactions: [interaction] }]);
  });

  it("keeps stream vars scoped to each workflow event", async () => {
    const workflow: WorkflowDefinition = {
      ...createWorkflow(),
      events: [
        {
          id: "producer",
          trigger: "trigger.chat.stream_chunk_received",
          when: true,
          steps: [{ type: "step.set.var", params: { name: "ready", value: true } }],
        },
        {
          id: "consumer",
          trigger: "trigger.chat.stream_chunk_received",
          when: { "==": [{ var: "vars.ready" }, true] },
          steps: [{ type: "step.set.var", params: { name: "observed", value: true } }],
        },
      ],
    };
    const executeWorkflowEvent = vi.fn().mockImplementation(async ({ workflowEvent, state }) => ({
      debugTrace: [],
      state: {
        run_id: state.run_id,
        vars: workflowEvent.id === "producer" ? { ready: true } : { observed: true },
        step_result: null,
      },
      interactions: [],
      composerActions: [],
      notifications: [],
    }));
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent,
    });

    await runtime.dispatch(createEvent(1, "A"));
    await runtime.dispatch(createEvent(2, "B"));

    expect(executeWorkflowEvent.mock.calls.map((call) => call[0].workflowEvent.id)).toEqual(["producer", "producer"]);
  });

  it("stores latest event in buffer while blocked but does not execute", async () => {
    const executeWorkflowEvent = vi.fn();
    const workflow = createWorkflow();
    const streamControlStore = createAutomationStreamControlStore();
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent,
      streamControlStore,
    });

    streamControlStore.markResumeBlocked(workflow.id, RUN_1);

    // dispatch while blocked — event is buffered, loop exits without executing
    await runtime.dispatch(createEvent(1, "A"));
    await runtime.dispatch(createEvent(2, "B"));

    expect(executeWorkflowEvent).not.toHaveBeenCalled();
  });

  it("does not execute buffered event even when the loop is re-entered while blocked", async () => {
    const executeWorkflowEvent = vi.fn();
    const workflow = createWorkflow();
    const streamControlStore = createAutomationStreamControlStore();
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent,
      streamControlStore,
    });

    streamControlStore.markResumeBlocked(workflow.id, RUN_1);

    // three dispatches while blocked — only the latest is kept, none executed
    await runtime.dispatch(createEvent(1, "A"));
    await runtime.dispatch(createEvent(2, "B"));
    await runtime.dispatch(createEvent(3, "C"));

    expect(executeWorkflowEvent).toHaveBeenCalledTimes(0);
  });

  it("discards buffered event after cleanup so subsequent dispatches are unaffected", async () => {
    const executeWorkflowEvent = vi.fn().mockResolvedValue({
      debugTrace: [],
      state: { run_id: RUN_1, vars: {}, step_result: null },
      interactions: [],
      composerActions: [],
      notifications: [],
    });
    const workflow = createWorkflow();
    const streamControlStore = createAutomationStreamControlStore();
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent,
      streamControlStore,
    });

    streamControlStore.markResumeBlocked(workflow.id, RUN_1);
    await runtime.dispatch(createEvent(1, "A"));

    // cleanup clears flights (and the buffered latestEvent inside them)
    runtime.cleanup();

    // after cleanup the block is also cleared, so a new dispatch should execute normally
    await runtime.dispatch(createEvent(2, "B"));

    // the buffered event from before cleanup must NOT be executed; only the post-cleanup dispatch runs
    expect(executeWorkflowEvent).toHaveBeenCalledTimes(1);
    expect(executeWorkflowEvent.mock.calls[0]?.[0].event.event.stream.sequence).toBe(2);
  });

  it("clears run-scoped guard and llm budgets during cleanup", async () => {
    const workflow = createWorkflow();
    const guardStore = createAutomationGuardStore();

    await executeStep(
      {
        type: "step.guard.max_runs",
        params: { max_runs: 1 },
      },
      {
        workflow: {
          id: workflow.id,
          name: workflow.name,
          run_id: RUN_1,
          trigger: workflow.events[0]!.trigger,
        },
        event: assertJsonObject(createEvent(1, "A").event, "event"),
        vars: {},
        step_result: null,
        runtime: {
          now: "2026-04-09T00:00:00Z",
          timeout_ms: trustedDurationMilliseconds(100),
          max_tokens_budget: 100,
          llm_call_budget: 1,
        },
      },
      { guardStore, streamControlStore: createAutomationStreamControlStore() },
    );

    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      executeWorkflowEvent: vi.fn(),
      guardStore,
    });

    runtime.cleanup();

    expect(guardStore.evaluateMaxRuns(workflow.id, RUN_1, 1)).toEqual({
      allowed: true,
      control: "continue",
    });
  });

  it("cooldown state persists across consecutive streams when a shared guardStore is injected", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);

    const workflow: WorkflowDefinition = {
      ...createWorkflow(),
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.stream_chunk_received",
          when: true,
          steps: [{ type: "step.guard.cooldown", params: { cooldown_ms: 5000 } }],
        },
      ],
    };

    const guardStore = createAutomationGuardStore();

    // First stream: cooldown is not yet active, executes and sets the activation timestamp
    const runtime1 = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      guardStore,
    });
    await runtime1.dispatch(createEvent(1, "A"));
    runtime1.cleanup();

    // Second stream within cooldown window: same guardStore sees the prior activation and blocks
    vi.setSystemTime(1000);
    const runtime2 = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_2,
      workflows: [workflow],
      guardStore,
    });
    // Blocked by cooldown: stop_workflow is not an error, execution completes with stop_workflow control
    await expect(runtime2.dispatch(createEvent(2, "B"))).resolves.toMatchObject({
      interactions: [],
      composerActions: [],
    });
    runtime2.cleanup();

    // Cooldown is still active: second activation timestamp should still be from t=0
    expect(guardStore.evaluateCooldown(workflow.id, 5000)).toEqual({
      allowed: false,
      control: "stop_workflow",
    });
  });

  it("cooldown allows re-execution after TTL expires across streams", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);

    const workflow: WorkflowDefinition = {
      ...createWorkflow(),
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.stream_chunk_received",
          when: true,
          steps: [{ type: "step.guard.cooldown", params: { cooldown_ms: 5000 } }],
        },
      ],
    };

    const guardStore = createAutomationGuardStore();

    // First stream triggers the cooldown
    const runtime1 = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: RUN_1,
      workflows: [workflow],
      guardStore,
    });
    await runtime1.dispatch(createEvent(1, "A"));
    runtime1.cleanup();

    // After TTL expires: cooldown should allow the next activation
    vi.setSystemTime(5000);
    expect(guardStore.evaluateCooldown(workflow.id, 5000)).toEqual({
      allowed: true,
      control: "continue",
    });
  });
});
