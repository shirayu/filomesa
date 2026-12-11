import { v4 as uuidv4 } from "uuid";
import {
  parseWorkflowId,
  parseWorkflowRunId,
  trustedDurationMilliseconds,
  trustedWorkflowRunId,
  type WorkflowRunId,
} from "@/types/semantic-types.gen";
import type { StepExecutionContext } from "./executor.control";
import type { NotifyUserDescriptor } from "./executor.notify";
import { assertJsonObject } from "./executor.shared";
import { type AutomationGuardStore, createAutomationGuardStore } from "./guards";
import { assertWorkflowInputValuesValid, resolveWorkflowInputValues } from "./inputValues";
import { WorkflowFailError } from "./runtime.errors";
import { createStepErrorHandler, runWorkflowStep, type StepRunState } from "./runtime.execution.step";
import type { DiagnosticStepTrace } from "./runtime.execution.types";
import { RETRY_MAX_ATTEMPTS, toStepAttemptFailure } from "./runtime.retry";
import { createAutomationStreamControlStore } from "./streamControl";
import type {
  AutomationTriggerEvent,
  ComposerAction,
  InteractionDefinition,
  JsonObject,
  StepControl,
  StepInput,
  WorkflowDefinition,
  WorkflowEventDefinition,
} from "./types";

export type { DiagnosticStepTrace } from "./runtime.execution.types";

/**
 * Explicit request-message mutation mode carried through the workflow run, not
 * re-derived later from role/text comparisons: `append` means the last mutating
 * step extended request_messages, `replace` means it fully replaced them.
 */
export type RequestMessagesMode = "unchanged" | "append" | "replace";

/**
 * Index of the first workflow-owned request message in the final event list.
 * A replacement owns the whole list, so a later append keeps the boundary at 0.
 */
export type RequestMessagesMutationStartIndex = number | null;

export type WorkflowExecutionStores = Pick<StepExecutionContext, "streamControlStore" | "guardStore">;

export const createWorkflowExecutionStores = (guardStore?: AutomationGuardStore): WorkflowExecutionStores => ({
  streamControlStore: createAutomationStreamControlStore(),
  guardStore: guardStore ?? createAutomationGuardStore(),
});

const INITIAL_WORKFLOW_ID = parseWorkflowId("00000000-0000-4000-8000-000000000000");
const WORKFLOW_RUNTIME_INITIAL_TIMEOUT_MS = trustedDurationMilliseconds(10_000);
const WORKFLOW_RUNTIME_INITIAL_MAX_TOKENS_BUDGET = 8_192;

/**
 * Frontend-owned initial runtime budget for workflow executions.
 * The backend workflow contract requires a budget but owns no defaults;
 * these seed values apply until a step or caller overrides them.
 */
const WORKFLOW_RUNTIME_DEFAULTS = {
  timeoutMs: WORKFLOW_RUNTIME_INITIAL_TIMEOUT_MS,
  maxTokensBudget: WORKFLOW_RUNTIME_INITIAL_MAX_TOKENS_BUDGET,
  llmCallBudget: RETRY_MAX_ATTEMPTS,
} as const;

const toStepControl = (value: StepControl | null | undefined, fallback: StepControl): StepControl => value ?? fallback;

export const createInitialStepInput = (
  event: AutomationTriggerEvent,
  persisted?: {
    vars?: JsonObject;
    step_result?: JsonObject | null;
  },
): StepInput => ({
  workflow: {
    id: INITIAL_WORKFLOW_ID,
    name: "",
    run_id: parseWorkflowRunId("initial-workflow-run"),
    trigger: event.trigger,
  },
  event: assertJsonObject(event.event, "event"),
  vars: persisted?.vars ?? {},
  step_result: persisted?.step_result ?? null,
  runtime: {
    now: new Date().toISOString(),
    timeout_ms: WORKFLOW_RUNTIME_DEFAULTS.timeoutMs,
    max_tokens_budget: WORKFLOW_RUNTIME_DEFAULTS.maxTokensBudget,
    llm_call_budget: WORKFLOW_RUNTIME_DEFAULTS.llmCallBudget,
  },
});

const createWorkflowEventScopedInput = (
  base: StepInput,
  workflow: WorkflowDefinition,
  workflowEvent: WorkflowEventDefinition,
  runId?: WorkflowRunId,
): StepInput => {
  assertWorkflowInputValuesValid(workflow);
  return {
    ...base,
    inputs: resolveWorkflowInputValues(workflow),
    workflow: {
      id: workflow.id,
      name: workflow.name,
      run_id: runId ?? trustedWorkflowRunId(`${workflow.id}:${uuidv4()}`),
      trigger: workflowEvent.trigger,
    },
  };
};

export const executeWorkflowEvent = async (
  workflow: WorkflowDefinition,
  workflowEvent: WorkflowEventDefinition,
  initialInput: StepInput,
  debugTrace: DiagnosticStepTrace[],
  storeContext: WorkflowExecutionStores,
  initialRequestMessagesMode: RequestMessagesMode = "unchanged",
  initialRequestMessagesMutationStartIndex: RequestMessagesMutationStartIndex = null,
  signal?: AbortSignal,
): Promise<WorkflowExecutionResult> => {
  const state: StepRunState = {
    current: createWorkflowEventScopedInput(initialInput, workflow, workflowEvent),
    requestMessagesMode: initialRequestMessagesMode,
    requestMessagesMutationStartIndex: initialRequestMessagesMutationStartIndex,
    interactions: [],
    composerActions: [],
    notifications: [],
  };
  const workflowErrorControl = toStepControl(workflow.on_error, "continue");
  const errorControl = toStepControl(workflowEvent.on_error, workflowErrorControl);
  const { run_id } = state.current.workflow;
  const stepExecutionContext = {
    workflowStepTypes: workflowEvent.steps.map((s) => s.type),
    ...storeContext,
    signal,
  };

  const handleStepError = createStepErrorHandler({
    workflow,
    workflowEvent,
    errorControl,
    run_id,
    debugTrace,
    notifications: state.notifications,
  });

  for (const step of workflowEvent.steps) {
    if (signal?.aborted) throw signal.reason ?? new Error("Automation execution aborted");
    try {
      const control = await runWorkflowStep({
        step,
        workflow,
        workflowEvent,
        stepExecutionContext,
        debugTrace,
        run_id,
        state,
      });
      if (control === "stop_workflow") break;
    } catch (error) {
      if (signal?.aborted) throw error;
      if (handleStepError(step, toStepAttemptFailure(error)) === "break") break;
    }
  }

  return {
    nextInput: state.current,
    interactions: state.interactions,
    composerActions: state.composerActions,
    notifications: state.notifications,
    requestMessagesMode: state.requestMessagesMode,
    requestMessagesMutationStartIndex: state.requestMessagesMutationStartIndex,
  };
};

export interface WorkflowExecutionResult {
  nextInput: StepInput;
  interactions: InteractionDefinition[];
  composerActions: ComposerAction[];
  notifications: NotifyUserDescriptor[];
  requestMessagesMode: RequestMessagesMode;
  requestMessagesMutationStartIndex: RequestMessagesMutationStartIndex;
}

export interface WorkflowExecutionState {
  run_id: WorkflowRunId;
  vars: JsonObject;
  step_result: JsonObject | null;
}

export interface WorkflowEventTriggerExecutionInput {
  workflow: WorkflowDefinition;
  workflowEvent: WorkflowEventDefinition;
  event: AutomationTriggerEvent;
  state?: WorkflowExecutionState;
}

export interface WorkflowTriggerExecutionResult {
  debugTrace: DiagnosticStepTrace[];
  state: WorkflowExecutionState;
  interactions: InteractionDefinition[];
  composerActions: ComposerAction[];
  notifications: NotifyUserDescriptor[];
}

export const executeWorkflowForTriggerEvent = async (
  { workflow, workflowEvent, event, state }: WorkflowEventTriggerExecutionInput,
  storeContext: WorkflowExecutionStores = createWorkflowExecutionStores(),
): Promise<WorkflowTriggerExecutionResult> => {
  const debugTrace: DiagnosticStepTrace[] = [];
  try {
    const result = await executeWorkflowEvent(
      workflow,
      workflowEvent,
      createWorkflowEventScopedInput(
        createInitialStepInput(event, { vars: state?.vars, step_result: state?.step_result }),
        workflow,
        workflowEvent,
        state?.run_id,
      ),
      debugTrace,
      storeContext,
    );

    return {
      debugTrace,
      state: {
        run_id: result.nextInput.workflow.run_id,
        vars: result.nextInput.vars,
        step_result: result.nextInput.step_result,
      },
      interactions: result.interactions,
      composerActions: result.composerActions,
      notifications: result.notifications,
    };
  } catch (err) {
    throw new WorkflowFailError(err instanceof Error ? err.message : "workflow failed", [workflow.id], debugTrace);
  }
};
