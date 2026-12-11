import { v4 as uuidv4 } from "uuid";
import type { DiagnosticStepTrace } from "@/features/chat/automation/runtime";
import type {
  AppendWorkflowExecutionRequest,
  WorkflowControl,
  WorkflowExecutionStepRecord,
} from "@/types/api/types.gen";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import type { SessionId, WorkflowId, WorkflowRunId } from "@/types/semantic-types.gen";
import {
  WORKFLOW_EXECUTION_STATUS,
  WORKFLOW_STEP_TRACE_STATUS,
  WORKFLOW_STEP_TYPES,
  WORKFLOW_TRIGGER_TYPES,
  type WorkflowExecutionStatus,
  type WorkflowStepType,
  type WorkflowTriggerType,
} from "@/types/workflow/contracts.gen";

const KNOWN_TRIGGER_TYPES = new Set<string>(WORKFLOW_TRIGGER_TYPES);
const KNOWN_STEP_TYPES = new Set<string>(WORKFLOW_STEP_TYPES);

const isKnownTriggerType = (value: string): value is WorkflowTriggerType => KNOWN_TRIGGER_TYPES.has(value);
const isKnownStepType = (value: string): value is WorkflowStepType => KNOWN_STEP_TYPES.has(value);

interface ExecutionGroupKey {
  workflow_id: WorkflowId;
  run_id: WorkflowRunId;
  // Definition-local workflow event correlation label, not a frontend-branded identifier (semantic-types.json workflow_event category).
  workflowEventLabel: string;
  trigger: string;
}

const toGroupKey = (step: DiagnosticStepTrace): ExecutionGroupKey => ({
  workflow_id: step.workflow_id,
  run_id: step.run_id,
  workflowEventLabel: step.event_id,
  trigger: step.trigger,
});

const groupKeyString = (key: ExecutionGroupKey): string =>
  `${key.workflow_id}\u0000${key.run_id}\u0000${key.workflowEventLabel}\u0000${key.trigger}`;

const stepControlForStatus = (status: DiagnosticStepTrace["status"]): WorkflowControl => {
  switch (status) {
    case WORKFLOW_STEP_TRACE_STATUS.APPLIED:
    case WORKFLOW_STEP_TRACE_STATUS.ERROR_CONTINUE:
      return "continue";
    case WORKFLOW_STEP_TRACE_STATUS.ERROR_STOP_WORKFLOW:
      return "stop_workflow";
    case WORKFLOW_STEP_TRACE_STATUS.ERROR_FAIL:
      return "fail";
  }
};

const executionStatusForGroup = (steps: DiagnosticStepTrace[]): WorkflowExecutionStatus => {
  if (steps.some((step) => step.status === WORKFLOW_STEP_TRACE_STATUS.ERROR_FAIL))
    return WORKFLOW_EXECUTION_STATUS.FAILED;
  if (steps.some((step) => step.status === WORKFLOW_STEP_TRACE_STATUS.ERROR_STOP_WORKFLOW))
    return WORKFLOW_EXECUTION_STATUS.STOPPED;
  return WORKFLOW_EXECUTION_STATUS.COMPLETED;
};

const errorCodeForGroup = (steps: DiagnosticStepTrace[]): DiagnosticStepTrace["error_code"] => {
  const failedStep = steps.find((step) => step.status === WORKFLOW_STEP_TRACE_STATUS.ERROR_FAIL);
  return failedStep?.error_code ?? null;
};

const requireKnownTrigger = (trigger: string): WorkflowTriggerType => {
  if (!isKnownTriggerType(trigger)) {
    throw new ClientCodedError(CLIENT_ERROR_CODE.WORKFLOW_EXECUTION_SAVE_UNSUPPORTED);
  }
  return trigger;
};

const requireKnownStepType = (stepType: string): WorkflowStepType => {
  if (!isKnownStepType(stepType)) {
    throw new ClientCodedError(CLIENT_ERROR_CODE.WORKFLOW_EXECUTION_SAVE_UNSUPPORTED);
  }
  return stepType;
};

const buildStepRecords = (
  traceExecutionLabel: string,
  steps: DiagnosticStepTrace[],
  timestamp: string,
): WorkflowExecutionStepRecord[] =>
  steps.map((step, index) => ({
    // lint: primitive-type-exempt - workflow-execution-history correlation identifier
    execution_id: traceExecutionLabel,
    step_index: index,
    step_id: step.step_id ?? null,
    step_type: requireKnownStepType(step.step_type),
    control: stepControlForStatus(step.status),
    started_at: timestamp,
    ended_at: timestamp,
    error_code: step.error_code ?? null,
  }));

/**
 * Group one activity-log entry's flat trace by (workflow_id, run_id, event_id, trigger)
 * and build one append request per group, since the backend natural key and
 * WorkflowExecutionRecordInput are scalar per workflow execution.
 */
export const buildAppendWorkflowExecutionRequests = ({
  sessionId,
  timestamp,
  trace,
}: {
  sessionId: SessionId;
  timestamp: string;
  trace: DiagnosticStepTrace[];
}): AppendWorkflowExecutionRequest[] => {
  const groupsInOrder: ExecutionGroupKey[] = [];
  const stepsByGroup = new Map<string, DiagnosticStepTrace[]>();
  const emissionIndexByGroup = new Map<string, number>();

  for (const step of trace) {
    const key = toGroupKey(step);
    const keyString = groupKeyString(key);
    const existing = stepsByGroup.get(keyString);
    if (existing) {
      existing.push(step);
    } else {
      groupsInOrder.push(key);
      stepsByGroup.set(keyString, [step]);
      emissionIndexByGroup.set(keyString, emissionIndexByGroup.size);
    }
  }

  const buildOneRequest = (key: ExecutionGroupKey, traceExecutionLabel: string): AppendWorkflowExecutionRequest => {
    const keyString = groupKeyString(key);
    const steps = stepsByGroup.get(keyString) ?? [];
    return {
      execution_record: {
        // lint: primitive-type-exempt - workflow-execution-history correlation identifier
        execution_id: traceExecutionLabel,
        session_id: sessionId,
        run_id: key.run_id,
        workflow_id: key.workflow_id,
        // lint: primitive-type-exempt - workflow-execution-history correlation identifier
        event_id: key.workflowEventLabel,
        trigger: requireKnownTrigger(key.trigger),
        emission_index: emissionIndexByGroup.get(keyString) ?? 0,
        status: executionStatusForGroup(steps),
        started_at: timestamp,
        ended_at: timestamp,
        error_code: errorCodeForGroup(steps),
        summary: null,
      },
      step_records: buildStepRecords(traceExecutionLabel, steps, timestamp),
    };
  };

  return groupsInOrder.map((key) => buildOneRequest(key, uuidv4()));
};
