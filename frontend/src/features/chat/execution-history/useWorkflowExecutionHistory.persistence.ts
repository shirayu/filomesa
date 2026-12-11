import { useTranslation } from "react-i18next";
import { buildAppendWorkflowExecutionRequests } from "@/features/chat/activityLog/workflowExecutionRecordMapping";
import type { DiagnosticStepTrace } from "@/features/chat/automation/runtime";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { apiClient } from "@/lib/api-client";
import { appendWorkflowExecutionApiWorkflowsExecutionsPost } from "@/types/api/sdk.gen";
import type { AppendWorkflowExecutionRequest } from "@/types/api/types.gen";
import type { SessionId } from "@/types/semantic-types.gen";

export interface SaveWorkflowExecutionHistoryVariables {
  sessionId: SessionId;
  timestamp: string;
  trace: DiagnosticStepTrace[];
}

const appendWorkflowExecutionRequest = async (body: AppendWorkflowExecutionRequest): Promise<boolean> => {
  const response = await appendWorkflowExecutionApiWorkflowsExecutionsPost({ client: apiClient, body });
  return response.data?.persisted ?? false;
};

/**
 * One activity-log entry's trace can span multiple (workflow_id, run_id) executions,
 * but the append endpoint accepts exactly one execution record per call, so saving
 * one entry issues one append call per distinct execution group.
 */
export const saveWorkflowExecutionHistoryEntry = async ({
  sessionId,
  timestamp,
  trace,
}: SaveWorkflowExecutionHistoryVariables): Promise<boolean> => {
  const requests = buildAppendWorkflowExecutionRequests({ sessionId, timestamp, trace });
  const results = await Promise.all(requests.map(appendWorkflowExecutionRequest));
  return results.every(Boolean);
};

export const useSaveWorkflowExecutionHistory = () => {
  const { t } = useTranslation();
  return useApiMutation({
    failurePolicy: {
      kind: "report",
      source: "chat",
      operationMessage: t("chat.parameters.workflows.debug.saveFailed"),
      dedupeScope: "workflow-execution-history-save",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    mutationFn: saveWorkflowExecutionHistoryEntry,
    successMessage: t("chat.parameters.workflows.debug.saved"),
  });
};
