import type { WorkflowId, WorkflowRunId } from "@/types/semantic-types.gen";
import { WORKFLOW_DEFAULTS } from "@/types/workflow/contracts.gen";
import { evaluateWhenExpressionImpl } from "./evaluator.runtime";
import type { NotifyUserDescriptor } from "./executor.notify";
import { assertJsonObject } from "./executor.shared";
import type { AutomationGuardStore } from "./guards";
import { resolveWorkflowInputValues } from "./inputValues";
import type { executeWorkflowForTriggerEvent } from "./runtime.execution";
import type { AutomationStreamControlStore } from "./streamControl";
import {
  EMPTY_DISPATCH_RESULT,
  type StreamDispatchResult,
  type StreamWorkflowEventState,
  type StreamWorkflowFlight,
} from "./streamRuntime.types";
import type {
  AutomationTriggerEvent,
  ComposerAction,
  InteractionDefinition,
  WorkflowDefinition,
  WorkflowEventDefinition,
} from "./types";

// lint: primitive-type-exempt - workflow-run correlation identifier
const createFlightKey = (chatScopeId: string, trigger: string, workflowId: WorkflowId, eventId: string): string =>
  `${chatScopeId}:${trigger}:${workflowId}:${eventId}`;

// lint: primitive-type-exempt - workflow-run correlation identifier
const createWorkflowEventStateKey = (workflowId: WorkflowId, eventId: string): string => `${workflowId}:${eventId}`;

export const getTriggeredEvents = (
  event: AutomationTriggerEvent,
  workflows: readonly WorkflowDefinition[],
): Array<{ workflow: WorkflowDefinition; workflowEvent: WorkflowEventDefinition }> => {
  const results: Array<{ workflow: WorkflowDefinition; workflowEvent: WorkflowEventDefinition }> = [];
  const sorted = workflows
    .filter((w) => w.enabled)
    .slice()
    .sort((left, right) => {
      const leftPriority = left.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY;
      const rightPriority = right.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY;
      if (leftPriority !== rightPriority) return leftPriority - rightPriority;
      return left.id.localeCompare(right.id);
    });
  for (const workflow of sorted) {
    const workflowEvents = workflow.events.slice().sort((left, right) => left.id.localeCompare(right.id));
    for (const workflowEvent of workflowEvents) {
      if (workflowEvent.trigger !== event.trigger) continue;
      if (workflowEvent.enabled === false) continue;
      results.push({ workflow, workflowEvent });
    }
  }
  return results;
};

const evaluateWhenCondition = (
  workflow: WorkflowDefinition,
  workflowEvent: WorkflowEventDefinition,
  event: AutomationTriggerEvent,
  workflowStates: Map<string, StreamWorkflowEventState>,
): boolean => {
  const workflowState = workflowStates.get(createWorkflowEventStateKey(workflow.id, workflowEvent.id))?.state;
  return evaluateWhenExpressionImpl(workflowEvent.when ?? WORKFLOW_DEFAULTS.WHEN, {
    event: assertJsonObject(event.event, "event"),
    vars: workflowState?.vars ?? {},
    step_result: workflowState?.step_result ?? null,
    inputs: resolveWorkflowInputValues(workflow),
  });
};

export interface FlightRunnerDeps {
  // lint: primitive-type-exempt - client-side UI identifier
  chatScopeId: string;
  runId: WorkflowRunId;
  streamControlStore: AutomationStreamControlStore;
  guardStore: AutomationGuardStore;
  resolvedExecuteWorkflowEvent: typeof executeWorkflowForTriggerEvent;
  onNotification?: (notification: NotifyUserDescriptor) => void;
  isStopped: () => boolean;
  stop: () => void;
}

/**
 * Owns the per-(workflow, event) flight queue: coalesces trigger events that
 * arrive while a flight is running into a single "latest wins" replay, so a
 * fast stream (e.g. token-by-token chunks) doesn't spawn overlapping workflow
 * executions for the same event.
 */
export const createFlightRunner = ({
  chatScopeId: chatScope,
  runId,
  streamControlStore,
  guardStore,
  resolvedExecuteWorkflowEvent,
  onNotification,
  isStopped,
  stop,
}: FlightRunnerDeps) => {
  const flights = new Map<string, StreamWorkflowFlight>();
  const workflowStates = new Map<string, StreamWorkflowEventState>();

  const isResumeBlocked = (workflowId: WorkflowId, workflowRunId: WorkflowRunId): boolean =>
    streamControlStore.isResumeBlocked(workflowId, workflowRunId);

  const dispatchNotifications = (notifications: NotifyUserDescriptor[]): void => {
    if (onNotification) {
      for (const notification of notifications) {
        onNotification(notification);
      }
    }
  };

  const checkAndEnforceSessionLimit = (workflowId: WorkflowId): boolean => {
    const guardResult = guardStore.evaluateSessionRunLimit(workflowId);
    if (!guardResult.allowed) {
      onNotification?.({ level: "warning", messageKey: "chat.workflow.sessionRunLimitReached" });
      stop();
      return false;
    }
    return true;
  };

  type FlightAccumulator = {
    interactions: InteractionDefinition[];
    composerActions: ComposerAction[];
    debugTrace: StreamDispatchResult["debugTrace"];
  };

  const executeOneIteration = async (
    workflow: WorkflowDefinition,
    workflowEvent: WorkflowEventDefinition,
    flight: StreamWorkflowFlight,
    acc: FlightAccumulator,
  ): Promise<"continue" | "break"> => {
    const nextEvent = flight.latestEvent!;
    flight.latestEvent = null;
    const stateKey = createWorkflowEventStateKey(workflow.id, workflowEvent.id);
    const workflowState = workflowStates.get(stateKey)?.state ?? { run_id: runId, vars: {}, step_result: null };
    if (isResumeBlocked(workflow.id, workflowState.run_id)) return "continue";
    if (!evaluateWhenCondition(workflow, workflowEvent, nextEvent, workflowStates)) return "continue";
    if (!checkAndEnforceSessionLimit(workflow.id)) return "break";

    const result = await resolvedExecuteWorkflowEvent({
      workflow,
      workflowEvent,
      event: nextEvent,
      state: workflowState,
    });
    guardStore.incrementSessionRunCount(workflow.id);
    workflowStates.set(stateKey, { workflowId: workflow.id, state: result.state });
    dispatchNotifications(result.notifications);
    acc.interactions.push(...result.interactions);
    acc.composerActions.push(...result.composerActions);
    acc.debugTrace.push(...result.debugTrace);
    return "continue";
  };

  const runFlightLoop = async (
    workflow: WorkflowDefinition,
    workflowEvent: WorkflowEventDefinition,
    flight: StreamWorkflowFlight,
  ): Promise<StreamDispatchResult> => {
    const acc: FlightAccumulator = { interactions: [], composerActions: [], debugTrace: [] };

    while (flight.latestEvent) {
      if (isStopped()) break;
      if ((await executeOneIteration(workflow, workflowEvent, flight, acc)) === "break") break;
    }

    return {
      interactions: acc.interactions,
      interactionStates:
        acc.interactions.length > 0 ? [{ workflow_id: workflow.id, interactions: acc.interactions }] : [],
      composerActions: acc.composerActions,
      debugTrace: acc.debugTrace,
      selectedWorkflowIds: [workflow.id],
    };
  };

  const consumeFlight = (
    workflow: WorkflowDefinition,
    workflowEvent: WorkflowEventDefinition,
    flightKey: string,
  ): Promise<StreamDispatchResult> => {
    const flight = flights.get(flightKey);
    if (!flight) {
      return Promise.resolve(EMPTY_DISPATCH_RESULT);
    }

    flight.currentPromise = runFlightLoop(workflow, workflowEvent, flight).finally(() => {
      flight.running = false;
      flight.currentPromise = null;
    });

    return flight.currentPromise;
  };

  const enqueueWorkflowEvent = (
    workflow: WorkflowDefinition,
    workflowEvent: WorkflowEventDefinition,
    event: AutomationTriggerEvent,
  ): Promise<StreamDispatchResult> => {
    const flightKey = createFlightKey(chatScope, event.trigger, workflow.id, workflowEvent.id);
    const flight = flights.get(flightKey) ?? {
      currentPromise: null,
      latestEvent: null,
      running: false,
    };
    flights.set(flightKey, flight);
    flight.latestEvent = event;

    if (flight.running) {
      return flight.currentPromise ?? Promise.resolve(EMPTY_DISPATCH_RESULT);
    }

    flight.running = true;
    return consumeFlight(workflow, workflowEvent, flightKey);
  };

  const awaitIdle = async (): Promise<void> => {
    const pending = [...flights.values()].flatMap((f) => (f.currentPromise ? [f.currentPromise] : []));
    await Promise.all(pending);
  };

  /** Snapshot of executed (workflowId, run_id) pairs, used by cleanup() to release guard/budget state. */
  const executedRunKeys = (): Array<{ workflowId: WorkflowId; runId: WorkflowRunId }> =>
    [...workflowStates.values()].map(({ workflowId, state }) => ({
      workflowId,
      runId: state.run_id,
    }));

  const clearState = (): void => {
    workflowStates.clear();
    flights.clear();
  };

  return { enqueueWorkflowEvent, awaitIdle, executedRunKeys, clearState };
};
