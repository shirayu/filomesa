import { WORKFLOW_STEP_TRACE_STATUS, type WorkflowStepTraceStatus } from "@/types/workflow/contracts.gen";
import { collapseWhitespace } from "@/utils/whitespace";
import type { WorkflowDebugField } from "./activityLogViewModel";

const MAX_CHARS_PER_LINE = 80;

export { MAX_CHARS_PER_LINE };

export const getCollapsedPreview = (value: string): string => {
  const truncate = (s: string) => (s.length <= MAX_CHARS_PER_LINE ? s : `${s.slice(0, MAX_CHARS_PER_LINE)}...`);
  try {
    const parsed = JSON.parse(value);
    if (Array.isArray(parsed)) return `[ ${parsed.length} items ] …`;
    if (parsed !== null && typeof parsed === "object") {
      const keys = Object.keys(parsed);
      return keys.length === 0 ? "{}" : `{ ${keys.slice(0, 3).join(", ")}${keys.length > 3 ? ", …" : ""} } …`;
    }
    return truncate(JSON.stringify(parsed));
  } catch {
    return truncate(collapseWhitespace(value));
  }
};

const getTraceRowToneClass = (status: WorkflowStepTraceStatus | undefined): string => {
  switch (status) {
    case WORKFLOW_STEP_TRACE_STATUS.APPLIED:
      return "bg-emerald-50/40 dark:bg-emerald-950/20";
    case WORKFLOW_STEP_TRACE_STATUS.ERROR_CONTINUE:
      return "bg-amber-50/40 dark:bg-amber-950/20";
    case WORKFLOW_STEP_TRACE_STATUS.ERROR_STOP_WORKFLOW:
      return "bg-orange-50/40 dark:bg-orange-950/20";
    case WORKFLOW_STEP_TRACE_STATUS.ERROR_FAIL:
      return "bg-red-50/40 dark:bg-red-950/20";
    default:
      return "bg-muted/40";
  }
};

export const getRowToneClass = (field: WorkflowDebugField): string => {
  if (field.kind === "trace") return getTraceRowToneClass(field.traceStatus);
  if (field.label.startsWith("before.")) return "bg-blue-50/40 dark:bg-blue-950/20";
  if (field.label.startsWith("after.")) return "bg-emerald-50/40 dark:bg-emerald-950/20";
  if (field.label === "event") return "bg-violet-50/40 dark:bg-violet-950/20";
  return "bg-muted/40";
};

export const getLabelColorClass = (field: WorkflowDebugField): string => {
  if (field.kind === "trace") return "text-violet-600 dark:text-violet-400";
  if (field.label.startsWith("before.")) return "text-blue-600 dark:text-blue-400";
  if (field.label.startsWith("after.")) return "text-emerald-600 dark:text-emerald-400";
  if (field.label === "event") return "text-violet-600 dark:text-violet-400";
  return "text-foreground/70";
};
