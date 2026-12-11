import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId, trustedWorkflowRunId, type WorkflowRunId } from "@/types/semantic-types.gen";
import { buildStreamChunkReceivedTriggerEvent } from "./events";
import { resetLlmTaskBudgets } from "./executor.llm";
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

describe("stream automation runtime flight", () => {
  beforeEach(() => {
    resetLlmTaskBudgets();
  });

  it("coalesces latest chunk while a workflow flight is running", async () => {
    let releaseExecution = () => {};
    const firstExecutionStarted = new Promise<void>((resolve) => {
      releaseExecution = resolve;
    });

    const executeWorkflowEvent = vi
      .fn()
      .mockImplementationOnce(async ({ state }: { state: { run_id: WorkflowRunId } }) => {
        await firstExecutionStarted;
        return {
          debugTrace: [],
          state: { run_id: state.run_id, vars: { sequence: 1 }, step_result: null },
          interactions: [],
          composerActions: [],
          notifications: [],
        };
      })
      .mockImplementationOnce(async ({ state }: { state: { run_id: WorkflowRunId } }) => ({
        debugTrace: [],
        state: { run_id: state.run_id, vars: { sequence: 3 }, step_result: null },
        interactions: [],
        composerActions: [],
        notifications: [],
      }));

    const runtime = createStreamAutomationRuntime({
      chatScopeId: "chat-1",
      runId: trustedWorkflowRunId("run-1"),
      workflows: [createWorkflow()],
      executeWorkflowEvent,
    });

    const firstDispatch = runtime.dispatch(createEvent(1, "A"));
    await Promise.resolve();
    const secondDispatch = runtime.dispatch(createEvent(2, "B"));
    const thirdDispatch = runtime.dispatch(createEvent(3, "C"));

    releaseExecution();
    await Promise.all([firstDispatch, secondDispatch, thirdDispatch]);

    expect(executeWorkflowEvent).toHaveBeenCalledTimes(2);
    expect(executeWorkflowEvent.mock.calls[0]?.[0].event.event.stream.sequence).toBe(1);
    expect(executeWorkflowEvent.mock.calls[1]?.[0].event.event.stream.sequence).toBe(3);
  });
});
