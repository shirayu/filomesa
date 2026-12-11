import type { WorkflowExecutionStatus } from "@/types/workflow/contracts.gen";

const STATUS_BADGE_CLASS_NAMES: Record<WorkflowExecutionStatus, string> = {
  started: "border-sky-200 bg-sky-50 text-sky-700",
  completed: "border-emerald-200 bg-emerald-50 text-emerald-700",
  failed: "border-red-200 bg-red-50 text-red-700",
  stopped: "border-amber-200 bg-amber-50 text-amber-700",
};

export const getExecutionStatusBadgeClassName = (status: WorkflowExecutionStatus) => STATUS_BADGE_CLASS_NAMES[status];

export const formatExecutionTimestamp = (value?: string | null) => {
  if (!value) {
    return "-";
  }

  return new Date(value).toLocaleString();
};

export const formatExecutionSummary = (summary: unknown) => {
  if (summary === null || summary === undefined) {
    return null;
  }

  return JSON.stringify(summary, null, 2);
};

// lint: primitive-type-exempt - workflow-local execution log identifier
export const sortExecutionEntries = <TEntry extends { execution_record: { execution_id: string; started_at: string } }>(
  entries: TEntry[],
) =>
  [...entries].sort((left, right) => {
    const startedAtDiff =
      new Date(right.execution_record.started_at).getTime() - new Date(left.execution_record.started_at).getTime();
    if (startedAtDiff !== 0) {
      return startedAtDiff;
    }

    return right.execution_record.execution_id.localeCompare(left.execution_record.execution_id);
  });
