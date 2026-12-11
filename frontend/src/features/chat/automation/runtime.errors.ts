import type { WorkflowId } from "@/types/semantic-types.gen";
import type { DiagnosticStepTrace } from "./runtime.execution.types";

export class WorkflowFailError extends Error {
  constructor(
    message: string,
    readonly selectedWorkflowIds: WorkflowId[],
    readonly debugTrace: DiagnosticStepTrace[],
  ) {
    super(message);
    this.name = "WorkflowFailError";
  }
}
