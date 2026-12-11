import type { WorkflowUseCaseErrorCode } from "@/types/workflow/contracts.gen";

export class WorkflowUseCaseError extends Error {
  readonly code: WorkflowUseCaseErrorCode;

  constructor(code: WorkflowUseCaseErrorCode, message: string) {
    super(message);
    this.code = code;
    this.name = "WorkflowUseCaseError";
  }
}
