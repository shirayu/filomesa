import type { WorkflowId, WorkflowRunId } from "@/types/semantic-types.gen";
import { clearLlmTaskBudget } from "./executor.llm";
import { type AutomationGuardStore, createAutomationGuardStore } from "./guards";
import { executeWorkflowForTriggerEvent } from "./runtime.execution";
import { type AutomationStreamControlStore, createAutomationStreamControlStore } from "./streamControl";
import { createFlightRunner, getTriggeredEvents } from "./streamRuntime.flight";
import {
  EMPTY_DISPATCH_RESULT,
  type StreamAutomationRuntime,
  type StreamAutomationRuntimeOptions,
  type StreamDispatchResult,
} from "./streamRuntime.types";
import type { AutomationTriggerEvent } from "./types";

export type {
  StreamAutomationRuntime,
  StreamAutomationRuntimeOptions,
  StreamDispatchResult,
  StreamWorkflowFlight,
} from "./streamRuntime.types";
export const createStreamAutomationRuntime = (options: StreamAutomationRuntimeOptions): StreamAutomationRuntime => {
  const { runId, workflows = [], executeWorkflowEvent, streamControlStore, guardStore, onNotification } = options;
  const localStreamControlStore: AutomationStreamControlStore =
    streamControlStore ?? createAutomationStreamControlStore();
  const localGuardStore: AutomationGuardStore = guardStore ?? createAutomationGuardStore();

  let stopped = false;
  const stop = (): void => {
    stopped = true;
  };

  const resolvedExecuteWorkflowEvent: typeof executeWorkflowForTriggerEvent = executeWorkflowEvent
    ? executeWorkflowEvent
    : (input) =>
        executeWorkflowForTriggerEvent(input, {
          streamControlStore: localStreamControlStore,
          guardStore: localGuardStore,
        });

  const flightRunner = createFlightRunner({
    ...options,
    runId,
    streamControlStore: localStreamControlStore,
    guardStore: localGuardStore,
    resolvedExecuteWorkflowEvent,
    onNotification,
    isStopped: () => stopped,
    stop,
  });

  const dispatch = async (event: AutomationTriggerEvent): Promise<StreamDispatchResult> => {
    if (stopped) return EMPTY_DISPATCH_RESULT;
    const selected = getTriggeredEvents(event, workflows);
    const results = await Promise.all(
      selected.map(({ workflow, workflowEvent }) => flightRunner.enqueueWorkflowEvent(workflow, workflowEvent, event)),
    );
    return {
      interactions: results.flatMap((r) => r.interactions),
      interactionStates: results.flatMap((r) => r.interactionStates ?? []),
      composerActions: results.flatMap((r) => r.composerActions),
      debugTrace: results.flatMap((r) => r.debugTrace),
      selectedWorkflowIds: [...new Set(results.flatMap((r) => r.selectedWorkflowIds))],
    };
  };

  const cleanup = (): void => {
    const runKeys = new Map<WorkflowId, Set<WorkflowRunId>>();
    const addRunKey = (workflowId: WorkflowId, scopedRunId: WorkflowRunId): void => {
      const workflowRunIds = runKeys.get(workflowId) ?? new Set<WorkflowRunId>();
      workflowRunIds.add(scopedRunId);
      runKeys.set(workflowId, workflowRunIds);
    };
    for (const workflow of workflows) {
      localStreamControlStore.clearResumeBlocked(workflow.id, runId);
      addRunKey(workflow.id, runId);
    }
    for (const executedRunKey of flightRunner.executedRunKeys()) {
      localStreamControlStore.clearResumeBlocked(executedRunKey.workflowId, executedRunKey.runId);
      addRunKey(executedRunKey.workflowId, executedRunKey.runId);
    }
    for (const [workflowId, scopedRunIds] of runKeys) {
      for (const scopedRunId of scopedRunIds) {
        localGuardStore.clear(workflowId, scopedRunId);
        clearLlmTaskBudget(workflowId, scopedRunId);
      }
    }
    for (const workflow of workflows) {
      localGuardStore.clearSession(workflow.id);
    }
    flightRunner.clearState();
  };

  return {
    dispatch,
    awaitIdle: flightRunner.awaitIdle,
    cleanup,
    stop,
  };
};
