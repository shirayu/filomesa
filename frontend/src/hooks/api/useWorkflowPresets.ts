import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { apiClient } from "@/lib/api-client";
import {
  importWorkflowPresetApiWorkflowsPresetsPresetIdImportPost,
  listWorkflowPresetsApiWorkflowsPresetsGet,
  updateWorkflowPresetApiWorkflowsPresetsUpdatePost,
} from "@/types/api/sdk.gen";
import type { WorkflowId, WorkflowPresetId } from "@/types/semantic-types.gen";
import { useApiMutation } from "./useApiMutation";
import { useApiQuery } from "./useApiQuery";

interface UseWorkflowPresetsOptions {
  enabled?: boolean;
}

export const useWorkflowPresets = ({ enabled = true }: UseWorkflowPresetsOptions = {}) => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [...CACHE_KEYS.WORKFLOW_PRESETS],
    queryFn: async () => {
      const response = await listWorkflowPresetsApiWorkflowsPresetsGet({ client: apiClient });
      return response.data;
    },
    enabled,
  });
};

export const useImportWorkflowPreset = (onSuccess?: () => void) => {
  const { t } = useTranslation();
  return useApiMutation({
    failurePolicy: {
      kind: "report",
      source: "workflow",
      operationMessage: t("chat.parameters.workflows.presets.importError"),
      dedupeScope: "workflow-preset-import",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    mutationFn: async (presetId: WorkflowPresetId) => {
      const response = await importWorkflowPresetApiWorkflowsPresetsPresetIdImportPost({
        client: apiClient,
        path: {
          preset_id: presetId,
        },
      });
      return response.data;
    },
    successMessage: t("chat.parameters.workflows.presets.importSuccess"),
    onSuccess: () => {
      onSuccess?.();
    },
  });
};

export interface UpdateWorkflowPresetInput {
  preset_id: WorkflowPresetId;
  workflow_id: WorkflowId;
  expected_updated_at: string;
  confirmed_fingerprint?: string;
}

export const useUpdateWorkflowPreset = (onSuccess?: () => void | Promise<void>) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  return useApiMutation({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    mutationFn: async (input: UpdateWorkflowPresetInput) => {
      const response = await updateWorkflowPresetApiWorkflowsPresetsUpdatePost({
        client: apiClient,
        body: input,
      });
      return response.data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: [...CACHE_KEYS.WORKFLOW_PRESETS] });
      void onSuccess?.();
    },
    successMessage: t("chat.parameters.workflows.presets.updateSuccess"),
    meta: { operation: t("chat.parameters.workflows.presets.updateButton") },
  });
};
