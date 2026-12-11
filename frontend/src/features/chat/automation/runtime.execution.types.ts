import type { ErrorCode } from "@/types/errors";
import type { DurationMilliseconds, WorkflowRunId } from "@/types/semantic-types.gen";
import type { WorkflowStepTrace } from "@/types/workflow/types.gen";

/**
 * WorkflowStepTrace extended with observability fields required by
 * docs/workflow/validation-and-operations.md:
 * run_id, trigger, event_id, error_code, retriable, attempt, duration_ms
 */
export interface DiagnosticStepTrace extends WorkflowStepTrace {
  run_id: WorkflowRunId;
  trigger: string;
  // lint: primitive-type-exempt - workflow-execution-history correlation identifier
  event_id: string;
  error_code?: ErrorCode | null;
  retriable: boolean;
  attempt?: number;
  duration_ms?: DurationMilliseconds;
  retry_scheduled?: boolean;
  retry_exhausted?: boolean;
}
