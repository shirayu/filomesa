import { type ErrorCode, VALIDATION_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ErrorCategory, ErrorResponse } from "@/types/api/types.gen";
import { createErrorId } from "@/types/errors";

const AUTOMATION_EXECUTION_ERROR_CODE = VALIDATION_ERROR_CODE.FIELD_INVALID;

export class AutomationExecutionError extends Error {
  public readonly errorResponse: ErrorResponse;

  constructor(errorResponse: ErrorResponse) {
    super(errorResponse.detail ?? "automation execution is not implemented");
    this.name = "AutomationExecutionError";
    this.errorResponse = errorResponse;
  }
}

export const createExecutionError = (detail: string, context?: Record<string, unknown>): AutomationExecutionError => {
  return createAutomationErrorResponse({
    detail,
    error_code: AUTOMATION_EXECUTION_ERROR_CODE,
    category: "validation",
    context: {
      module: "chat.automation.executor",
      ...context,
    },
  });
};

export const createAutomationErrorResponse = ({
  detail,
  error_code,
  category,
  context,
}: {
  detail: string;
  error_code: ErrorCode;
  category: ErrorCategory;
  context?: Record<string, unknown>;
}): AutomationExecutionError => {
  return new AutomationExecutionError({
    detail,
    error_id: createErrorId(),
    error_code,
    category,
    workflow_error_policy: null,
    context: {
      module: "chat.automation.executor",
      ...context,
    },
  });
};
