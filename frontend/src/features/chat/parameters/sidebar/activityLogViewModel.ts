import type {
  ActivityLogEntry,
  ErrorActivityLogEntry,
  WorkflowActivityLogEntry,
  WorkflowInteractionActivityLogEntry,
} from "@/features/chat/activityLog/types";
import { WORKFLOW_STEP_TRACE_STATUS, type WorkflowStepTraceStatus } from "@/types/workflow/contracts.gen";

export type DebugEntryOutcome = "success" | "fail" | "stopped";

export interface WorkflowDebugField {
  label: string;
  value: string;
  kind?: "trace" | undefined;
  traceStatus?: WorkflowStepTraceStatus | undefined;
}

export const toCopyableActivityLogEntry = (entry: ActivityLogEntry): ActivityLogEntry => {
  if (entry.kind !== "error" || !entry.clientErrorCode) {
    return entry;
  }
  return {
    kind: "error",
    id: entry.id,
    timestamp: entry.timestamp,
    source: entry.source,
    message: entry.message,
    errorName: entry.errorName,
    clientErrorCode: entry.clientErrorCode,
    ...(entry.safeDetail !== undefined ? { safeDetail: entry.safeDetail } : {}),
  };
};

const toPrettyJson = (value: unknown): string => JSON.stringify(value, null, 2);

type TraceActivityLogEntry =
  | Pick<WorkflowActivityLogEntry, "trace">
  | Pick<WorkflowInteractionActivityLogEntry, "trace">;

export const getDebugEntryOutcome = (log: TraceActivityLogEntry): DebugEntryOutcome => {
  const hasFail = log.trace.some((t) => t.status === WORKFLOW_STEP_TRACE_STATUS.ERROR_FAIL);
  if (hasFail) return "fail";
  const hasStopped = log.trace.some(
    (t) =>
      t.status === WORKFLOW_STEP_TRACE_STATUS.ERROR_STOP_WORKFLOW ||
      (t.status === WORKFLOW_STEP_TRACE_STATUS.ERROR_CONTINUE && !t.retry_scheduled),
  );
  if (hasStopped) return "stopped";
  return "success";
};

export const buildWorkflowDebugFields = (log: WorkflowActivityLogEntry): WorkflowDebugField[] => {
  const fields: WorkflowDebugField[] = [
    { label: "schema_version", value: toPrettyJson(log.schema_version) },
    { label: "trigger", value: log.trigger },
    {
      label: "selected_workflows",
      value: log.selectedWorkflowIds.length > 0 ? log.selectedWorkflowIds.map(String).join(", ") : "(none)",
    },
    { label: "event", value: toPrettyJson(log.event) },
    { label: "before.context", value: toPrettyJson(log.before.context) },
    { label: "after.context", value: toPrettyJson(log.after.context) },
  ];

  log.trace.forEach((step, i) => {
    const stepLabel = step.step_id ?? step.step_type ?? `step[${i}]`;
    fields.push({
      label: `${stepLabel}[${i}]`,
      value: toPrettyJson(step),
      kind: "trace",
      traceStatus: step.status,
    });
  });

  return fields;
};

export const buildErrorLogFields = (log: ErrorActivityLogEntry): WorkflowDebugField[] => {
  const fields: WorkflowDebugField[] = [{ label: "source", value: log.source }];
  if (log.clientErrorCode) {
    fields.push({ label: "clientErrorCode", value: log.clientErrorCode });
  } else {
    fields.push({ label: "errorName", value: log.errorName });
  }
  fields.push({ label: "message", value: log.message });
  if (log.safeDetail !== undefined) {
    fields.push({ label: "safeDetail", value: log.safeDetail });
  }
  if (!log.clientErrorCode && log.context && Object.keys(log.context).length > 0) {
    fields.push({ label: "context", value: toPrettyJson(log.context) });
  }
  return fields;
};

export const buildWorkflowInteractionFields = (log: WorkflowInteractionActivityLogEntry): WorkflowDebugField[] => {
  const fields: WorkflowDebugField[] = [
    { label: "schema_version", value: toPrettyJson(log.schema_version) },
    { label: "trigger", value: log.trigger },
    {
      label: "selected_workflows",
      value: log.selectedWorkflowIds.length > 0 ? log.selectedWorkflowIds.map(String).join(", ") : "(none)",
    },
    { label: "event", value: toPrettyJson(log.event) },
    { label: "interaction_states", value: toPrettyJson(log.interactionStates) },
  ];

  log.trace.forEach((step, i) => {
    const stepLabel = step.step_id ?? step.step_type ?? `step[${i}]`;
    fields.push({
      label: `${stepLabel}[${i}]`,
      value: toPrettyJson(step),
      kind: "trace",
      traceStatus: step.status,
    });
  });

  return fields;
};

export const buildActivityLogFields = (log: ActivityLogEntry): WorkflowDebugField[] => {
  if (log.kind === "workflow") {
    return buildWorkflowDebugFields(log);
  }
  if (log.kind === "workflow_interaction") {
    return buildWorkflowInteractionFields(log);
  }
  return buildErrorLogFields(log);
};

export const getActivityLogEntryOutcome = (entry: ActivityLogEntry): DebugEntryOutcome | null => {
  if (entry.kind === "workflow" || entry.kind === "workflow_interaction") {
    return entry.selectedWorkflowIds.length > 0 ? getDebugEntryOutcome(entry) : null;
  }
  return "fail";
};
