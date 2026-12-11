import { EXTERNAL_API_ERROR_CODE } from "@/types/api/contracts.gen";
import {
  type DurationMilliseconds,
  parseDurationMilliseconds,
  trustedDurationMilliseconds,
  type WorkflowRunId,
} from "@/types/semantic-types.gen";
import { WORKFLOW_STEP_TRACE_STATUS, WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";
import { executeStep } from "./executor";
import type { StepExecutionContext } from "./executor.control";
import { appendErrorTrace, getExecutionErrorCode } from "./runtime.execution.trace";
import type { DiagnosticStepTrace } from "./runtime.execution.types";
import type { StepInput, WorkflowDefinition, WorkflowEventDefinition } from "./types";

const WORKFLOW_TRACE_STATUS = WORKFLOW_STEP_TRACE_STATUS;
export const RETRY_MAX_ATTEMPTS = 3;
const RETRY_BASE_BACKOFF_MS = trustedDurationMilliseconds(100);
const RETRYABLE_ERROR_CODES: ReadonlySet<string> = new Set(Object.values(EXTERNAL_API_ERROR_CODE));
const isRecord = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === "object";

const getRetryBackoffMs = (attempt: number): DurationMilliseconds =>
  parseDurationMilliseconds(attempt * RETRY_BASE_BACKOFF_MS);

const waitForRetryBackoff = async (attempt: number): Promise<void> => {
  await new Promise<void>((resolve) => globalThis.setTimeout(resolve, getRetryBackoffMs(attempt)));
};

export const isRetriableStepError = (step: WorkflowEventDefinition["steps"][number], error: unknown): boolean => {
  if (step.type !== WORKFLOW_STEP_TYPE.RUN_LLM_TASK) return false;
  const errorCode = getExecutionErrorCode(error);
  return errorCode !== null && RETRYABLE_ERROR_CODES.has(errorCode);
};

const getDurationMs = (startedAt: number): DurationMilliseconds =>
  parseDurationMilliseconds(Math.max(0, Date.now() - startedAt));

type ExecutedStepOutput = Awaited<ReturnType<typeof executeStep>>;

export interface StepAttemptResult {
  output: ExecutedStepOutput;
  attempt: number;
  duration_ms: DurationMilliseconds;
}

export interface StepAttemptFailure {
  error: unknown;
  attempt: number;
  duration_ms: DurationMilliseconds;
  retriable: boolean;
  retry_exhausted: boolean;
}

export const executeStepWithRetry = async ({
  workflow,
  workflowEvent,
  step,
  current,
  stepExecutionContext,
  debugTrace,
  workflowRunKey,
}: {
  workflow: WorkflowDefinition;
  workflowEvent: WorkflowEventDefinition;
  step: WorkflowEventDefinition["steps"][number];
  current: StepInput;
  stepExecutionContext: StepExecutionContext;
  debugTrace: DiagnosticStepTrace[];
  workflowRunKey: WorkflowRunId;
}): Promise<StepAttemptResult> => {
  for (let attempt = 1; attempt <= RETRY_MAX_ATTEMPTS; attempt += 1) {
    const startedAt = Date.now();
    try {
      const output = await executeStep(
        {
          type: step.type,
          id: step.id,
          params: step.params,
        },
        current,
        {
          ...stepExecutionContext,
          shouldDeferStepFallback: (error) => attempt < RETRY_MAX_ATTEMPTS && isRetriableStepError(step, error),
        },
      );
      return { output, attempt, duration_ms: getDurationMs(startedAt) };
    } catch (error) {
      const duration_ms = getDurationMs(startedAt);
      const retriable = isRetriableStepError(step, error);
      if (retriable && attempt < RETRY_MAX_ATTEMPTS) {
        appendErrorTrace({
          debugTrace,
          workflow,
          workflowEvent,
          step,
          status: WORKFLOW_TRACE_STATUS.ERROR_CONTINUE,
          error,
          run_id: workflowRunKey,
          retriable: true,
          retry_scheduled: true,
          attempt,
          duration_ms,
        });
        await waitForRetryBackoff(attempt);
        continue;
      }
      throw {
        error,
        attempt,
        duration_ms,
        retriable,
        retry_exhausted: retriable && attempt >= RETRY_MAX_ATTEMPTS,
      } satisfies StepAttemptFailure;
    }
  }
  throw new Error("workflow retry executor exceeded bounded attempts");
};

export const toStepAttemptFailure = (failure: unknown): StepAttemptFailure => {
  if (isRecord(failure)) {
    const candidate = failure;
    if (
      "error" in candidate &&
      typeof candidate.attempt === "number" &&
      typeof candidate.duration_ms === "number" &&
      typeof candidate.retriable === "boolean" &&
      typeof candidate.retry_exhausted === "boolean"
    ) {
      return {
        error: candidate.error,
        attempt: candidate.attempt,
        duration_ms: parseDurationMilliseconds(candidate.duration_ms),
        retriable: candidate.retriable,
        retry_exhausted: candidate.retry_exhausted,
      };
    }
  }
  return {
    error: failure,
    attempt: 1,
    duration_ms: trustedDurationMilliseconds(0),
    retriable: false,
    retry_exhausted: false,
  };
};
