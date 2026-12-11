import { apiClient } from "@/lib/api-client";
import { listWorkflowExecutionLogsApiWorkflowsExecutionsGet } from "@/types/api/sdk.gen";
import type { ListWorkflowExecutionLogsResponse } from "@/types/api/types.gen";
import type { SessionId, WorkflowId, WorkflowRunId } from "@/types/semantic-types.gen";
import type { WorkflowExecutionStatus } from "@/types/workflow/contracts.gen";

export interface WorkflowExecutionHistoryFilters {
  status?: WorkflowExecutionStatus;
  workflowId?: WorkflowId;
  runId?: WorkflowRunId;
}

export interface ListWorkflowExecutionHistoryParams extends WorkflowExecutionHistoryFilters {
  sessionId: SessionId;
  signal?: AbortSignal;
  cursor?: string;
  limit?: number;
}

export type WorkflowExecutionHistory = ListWorkflowExecutionLogsResponse;
export type WorkflowExecutionLogEntry = ListWorkflowExecutionLogsResponse["entries"][number];

export const DEFAULT_WORKFLOW_EXECUTION_HISTORY_LIMIT = 20;

export const listWorkflowExecutionHistory = async ({
  sessionId,
  signal,
  cursor,
  limit,
  status,
  workflowId,
  runId,
}: ListWorkflowExecutionHistoryParams): Promise<WorkflowExecutionHistory> => {
  const response = await listWorkflowExecutionLogsApiWorkflowsExecutionsGet({
    client: apiClient,
    query: {
      cursor,
      limit,
      status,
      workflow_id: workflowId,
      run_id: runId,
      session_id: sessionId,
    },
    ...(signal ? { signal } : {}),
  });
  if (!response.data) {
    throw new Error("Failed to fetch workflow execution history");
  }
  return response.data;
};
