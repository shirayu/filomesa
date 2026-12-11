import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useUpdateWorkflowPreset } from "@/hooks/api/useWorkflowPresets";
import { SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import type { WorkflowPresetSummary } from "@/types/api/types.gen";
import { parseErrorResponse } from "@/types/errorResponse";
import { isBackendResponseError } from "@/types/errors";
import type { WorkflowId } from "@/types/semantic-types.gen";
import type { WorkflowDefinition } from "../../automation/types";

export type PresetUpdateConfirmation = {
  workflow: WorkflowDefinition;
  preset: WorkflowPresetSummary;
  fingerprint: string;
} | null;

interface UseWorkflowPresetUpdateOptions {
  isEditable: boolean;
  getWorkflowRevision?: (workflowId: WorkflowId) => string | null;
  onReloadWorkflows?: () => Promise<void>;
}

const getPresetConflictFingerprint = (error: unknown): string | null => {
  const response = isBackendResponseError(error) ? error.response : parseErrorResponse(error);
  if (response?.error_code !== SERVER_ERROR_CODE.WORKFLOW_PRESET_UPDATE_CONFLICT) return null;
  const fingerprint = response.context?.current_fingerprint;
  return typeof fingerprint === "string" ? fingerprint : null;
};

export const useWorkflowPresetUpdate = ({
  isEditable,
  getWorkflowRevision,
  onReloadWorkflows,
}: UseWorkflowPresetUpdateOptions) => {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("workflow");
  const [confirmation, setConfirmation] = useState<PresetUpdateConfirmation>(null);
  const [updatingWorkflowId, setUpdatingWorkflowId] = useState<WorkflowId | null>(null);
  const updateMutation = useUpdateWorkflowPreset(() => onReloadWorkflows?.());

  const requestUpdate = async (
    workflow: WorkflowDefinition,
    preset: WorkflowPresetSummary,
    confirmedFingerprint?: string,
  ) => {
    if (!isEditable) return;
    const expectedUpdatedAt = getWorkflowRevision?.(workflow.id);
    if (!expectedUpdatedAt) {
      handleError(new Error("workflow revision is not available"), t("chat.parameters.workflows.updateFailed"));
      return;
    }
    setUpdatingWorkflowId(workflow.id);
    try {
      await updateMutation.mutateAsync({
        preset_id: preset.preset_id,
        workflow_id: workflow.id,
        expected_updated_at: expectedUpdatedAt,
        ...(confirmedFingerprint ? { confirmed_fingerprint: confirmedFingerprint } : {}),
      });
    } catch (error) {
      const fingerprint = getPresetConflictFingerprint(error);
      if (!confirmedFingerprint && fingerprint) {
        setConfirmation({ workflow, preset, fingerprint });
      } else {
        handleError(error, t("chat.parameters.workflows.updateFailed"));
      }
    } finally {
      setUpdatingWorkflowId(null);
    }
  };

  return {
    confirmation,
    setConfirmation,
    updatingWorkflowId,
    requestUpdate,
  };
};
