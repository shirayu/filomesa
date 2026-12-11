import type { DiagnosticStepTrace } from "@/features/chat/automation/runtime";
import type { InteractionDefinition } from "@/features/chat/automation/types";
import type { ClientErrorCode, ErrorCode, ErrorSource } from "@/types/errors";
import type { WorkflowId } from "@/types/semantic-types.gen";
import type { JsonObject } from "@/types/workflow/types.gen";

export type { DiagnosticStepTrace, JsonObject };

export interface WorkflowInteractionLogState {
  workflow_id: WorkflowId;
  interactions: InteractionDefinition[];
}

export const WORKFLOW_ACTIVITY_LOG_SCHEMA_VERSION = 1 as const;
type WorkflowActivityLogSchemaVersion = typeof WORKFLOW_ACTIVITY_LOG_SCHEMA_VERSION;

export interface WorkflowActivityLogEntry {
  kind: "workflow";
  id: string;
  schema_version: WorkflowActivityLogSchemaVersion;
  timestamp: string;
  trigger: string;
  event: JsonObject;
  selectedWorkflowIds: WorkflowId[];
  trace: DiagnosticStepTrace[];
  before: { context: JsonObject };
  after: { context: JsonObject };
}

export interface WorkflowInteractionActivityLogEntry {
  kind: "workflow_interaction";
  id: string;
  schema_version: WorkflowActivityLogSchemaVersion;
  timestamp: string;
  trigger: string;
  event: JsonObject;
  selectedWorkflowIds: WorkflowId[];
  trace: DiagnosticStepTrace[];
  interactionStates: WorkflowInteractionLogState[];
}

export interface ErrorActivityLogEntry {
  kind: "error";
  id: string;
  timestamp: string;
  source: Exclude<ErrorSource, "workflow">;
  message: string;
  errorName: ErrorCode;
  clientErrorCode?: ClientErrorCode;
  safeDetail?: string;
  context?: Record<string, unknown> | null;
}

export type ActivityLogEntry = WorkflowActivityLogEntry | WorkflowInteractionActivityLogEntry | ErrorActivityLogEntry;
