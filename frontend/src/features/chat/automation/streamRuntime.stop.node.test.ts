import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId, trustedWorkflowRunId, type WorkflowRunId } from "@/types/semantic-types.gen";
import { buildStreamChunkReceivedTriggerEvent } from "./events";
import { resetLlmTaskBudgets } from "./executor.llm";
import { createAutomationGuardStore } from "./guards";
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

const makeOkResult = (runId: WorkflowRunId = trustedWorkflowRunId("run-1")) => ({
  debugTrace: [],
  state: { run_id: runId, vars: {}, step_result: null },
  interactions: [],
  composerActions: [],
  notifications: [],
});

describe("stream automation runtime — stop and session limit", () => {
  beforeEach(() => {
    resetLlmTaskBudgets();
  });

  it("stop() prevents dispatch from executing", async () => {
    const executeWorkflowEvent = vi.fn().mockResolvedValue(makeOkResult());
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: trustedWorkflowRunId("run-1"),
      workflows: [createWorkflow()],
      executeWorkflowEvent,
    });

    runtime.stop();
    const result = await runtime.dispatch(createEvent(1, "A"));

    expect(executeWorkflowEvent).not.toHaveBeenCalled();
    expect(result).toEqual({
      interactions: [],
      interactionStates: [],
      composerActions: [],
      debugTrace: [],
      selectedWorkflowIds: [],
    });
  });

  it("stop() breaks the consumeFlight loop mid-run", async () => {
    let releaseExecution = () => {};
    const firstExecutionStarted = new Promise<void>((resolve) => {
      releaseExecution = resolve;
    });

    const executeWorkflowEvent = vi
      .fn()
      .mockImplementationOnce(async ({ state }: { state: { run_id: WorkflowRunId } }) => {
        await firstExecutionStarted;
        return makeOkResult(state.run_id);
      });

    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: trustedWorkflowRunId("run-1"),
      workflows: [createWorkflow()],
      executeWorkflowEvent,
    });

    const firstDispatch = runtime.dispatch(createEvent(1, "A"));
    await Promise.resolve();
    void runtime.dispatch(createEvent(2, "B"));
    runtime.stop();
    releaseExecution();
    await firstDispatch;

    expect(executeWorkflowEvent).toHaveBeenCalledTimes(1);
  });

  it("session run limit exceeded stops the runtime and fires onNotification", async () => {
    const executeWorkflowEvent = vi.fn().mockResolvedValue(makeOkResult());
    const onNotification = vi.fn();
    const guardStore = createAutomationGuardStore();
    for (let i = 0; i < 50; i++) {
      guardStore.incrementSessionRunCount(createWorkflow().id);
    }

    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: trustedWorkflowRunId("run-1"),
      workflows: [createWorkflow()],
      executeWorkflowEvent,
      guardStore,
      onNotification,
    });

    await runtime.dispatch(createEvent(1, "A"));

    expect(executeWorkflowEvent).not.toHaveBeenCalled();
    expect(onNotification).toHaveBeenCalledWith({
      level: "warning",
      messageKey: "chat.workflow.sessionRunLimitReached",
    });
    await runtime.dispatch(createEvent(2, "B"));
    expect(executeWorkflowEvent).not.toHaveBeenCalled();
  });

  it("session run limit is not reached under normal usage", async () => {
    const executeWorkflowEvent = vi.fn().mockResolvedValue(makeOkResult());
    const onNotification = vi.fn();
    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: trustedWorkflowRunId("run-1"),
      workflows: [createWorkflow()],
      executeWorkflowEvent,
      onNotification,
    });

    for (let i = 1; i <= 10; i++) {
      await runtime.dispatch(createEvent(i, "A"));
    }

    expect(executeWorkflowEvent).toHaveBeenCalledTimes(10);
    expect(onNotification).not.toHaveBeenCalled();
  });

  it("cleanup() clears session run counters so a new runtime starts fresh", async () => {
    const guardStore = createAutomationGuardStore();
    const workflow = createWorkflow();
    for (let i = 0; i < 50; i++) {
      guardStore.incrementSessionRunCount(workflow.id);
    }

    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: trustedWorkflowRunId("run-1"),
      workflows: [workflow],
      executeWorkflowEvent: vi.fn().mockResolvedValue(makeOkResult()),
      guardStore,
    });
    runtime.cleanup();

    expect(guardStore.evaluateSessionRunLimit(workflow.id)).toEqual({ allowed: true, control: "continue" });
  });
});
