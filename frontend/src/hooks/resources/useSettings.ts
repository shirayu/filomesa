import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { apiClient } from "@/lib/api-client";
import {
  getLlmCatalogStatusApiAdminSettingsLlmCatalogStatusGet,
  getSystemSettingsApiAdminSettingsGet,
  refreshLlmCatalogApiAdminSettingsLlmCatalogRefreshPost,
  updateChatStreamingSettingsApiAdminSettingsChatStreamingPut,
  updateExportLimitSettingsApiAdminSettingsExportPut,
  updateLlmCatalogSettingsApiAdminSettingsLlmCatalogPut,
  updateMaintenanceSettingsApiAdminSettingsMaintenancePut,
  updateMediaCleanupPolicyApiAdminSettingsMediaCleanupPut,
  updateMediaSettingsApiAdminSettingsMediaPut,
  updateModelSelectorSettingsApiAdminSettingsModelSelectorPut,
} from "@/types/api/sdk.gen";
import type {
  ChatStreamingSettings,
  LiteLlmCatalogSettings,
  MaintenanceExecutionSettings,
  MediaSettings,
  ModelSelectorSettings,
  SystemMediaCleanupPolicy,
  SystemSettingsResponse,
  UpdateExportLimitSettingsRequest,
} from "@/types/api/types.gen";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";

export const useSystemSettings = () => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: CACHE_KEYS.SYSTEM_SETTINGS || ["system-settings"],
    queryFn: async () => {
      const response = await getSystemSettingsApiAdminSettingsGet({
        client: apiClient,
      });
      return response.data;
    },
    staleTime: CACHE_CONFIG.CONFIG.staleTime,
    gcTime: CACHE_CONFIG.CONFIG.gcTime,
  });
};

const useSettingsMutation = <TBody>(
  mutationFn: (data: TBody) => Promise<SystemSettingsResponse>,
  successMessage = "System settings updated successfully",
) => {
  const queryClient = useQueryClient();
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn,
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("settings.messages.saveError"),
      dedupeScope: "system-settings-save",
      reasonSpecificOperationMessage: "client-coded",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    successMessage,
    onSuccess: (data) => {
      queryClient.setQueryData(CACHE_KEYS.SYSTEM_SETTINGS || ["system-settings"], data);
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.SYSTEM_SETTINGS || ["system-settings"] });
    },
  });
};

export const useUpdateMediaSettings = () =>
  useSettingsMutation(async (data: MediaSettings) => {
    const response = await updateMediaSettingsApiAdminSettingsMediaPut({
      client: apiClient,
      body: data,
    });
    if (!response.data) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.SETTINGS_UPDATE_RESPONSE_MISSING, undefined, {
        endpoint: "media",
        responseDataPresent: false,
      });
    }
    return response.data;
  });

export const useUpdateExportLimitSettings = () =>
  useSettingsMutation(async (data: UpdateExportLimitSettingsRequest) => {
    const response = await updateExportLimitSettingsApiAdminSettingsExportPut({
      client: apiClient,
      body: data,
    });
    if (!response.data) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.SETTINGS_UPDATE_RESPONSE_MISSING, undefined, {
        endpoint: "export",
        responseDataPresent: false,
      });
    }
    return response.data;
  });

export const useUpdateMediaCleanupPolicy = () =>
  useSettingsMutation(async (data: SystemMediaCleanupPolicy) => {
    const response = await updateMediaCleanupPolicyApiAdminSettingsMediaCleanupPut({
      client: apiClient,
      body: data,
    });
    if (!response.data) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.SETTINGS_UPDATE_RESPONSE_MISSING, undefined, {
        endpoint: "media",
        responseDataPresent: false,
      });
    }
    return response.data;
  });

export const useUpdateMaintenanceSettings = () =>
  useSettingsMutation(async (data: MaintenanceExecutionSettings) => {
    const response = await updateMaintenanceSettingsApiAdminSettingsMaintenancePut({
      client: apiClient,
      body: data,
    });
    if (!response.data) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.SETTINGS_UPDATE_RESPONSE_MISSING, undefined, {
        endpoint: "maintenance",
        responseDataPresent: false,
      });
    }
    return response.data;
  });

export const useUpdateChatStreamingSettings = () =>
  useSettingsMutation(async (data: ChatStreamingSettings) => {
    const response = await updateChatStreamingSettingsApiAdminSettingsChatStreamingPut({
      client: apiClient,
      body: data,
    });
    if (!response.data) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.SETTINGS_UPDATE_RESPONSE_MISSING, undefined, {
        endpoint: "chat-streaming",
        responseDataPresent: false,
      });
    }
    return response.data;
  });

export const useUpdateModelSelectorSettings = () =>
  useSettingsMutation(async (data: ModelSelectorSettings) => {
    const response = await updateModelSelectorSettingsApiAdminSettingsModelSelectorPut({
      client: apiClient,
      body: data,
    });
    if (!response.data) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.SETTINGS_UPDATE_RESPONSE_MISSING, undefined, {
        endpoint: "model-selector",
        responseDataPresent: false,
      });
    }
    return response.data;
  });

export const useUpdateLlmCatalogSettings = () =>
  useSettingsMutation(async (data: LiteLlmCatalogSettings) => {
    const response = await updateLlmCatalogSettingsApiAdminSettingsLlmCatalogPut({
      client: apiClient,
      body: data,
    });
    if (!response.data) {
      throw new ClientCodedError(CLIENT_ERROR_CODE.SETTINGS_UPDATE_RESPONSE_MISSING, undefined, {
        endpoint: "llm-catalog",
        responseDataPresent: false,
      });
    }
    return response.data;
  });

export const useLlmCatalogStatus = () => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: CACHE_KEYS.LLM_CATALOG_STATUS,
    queryFn: async () => {
      const response = await getLlmCatalogStatusApiAdminSettingsLlmCatalogStatusGet({
        client: apiClient,
      });
      return response.data;
    },
    staleTime: CACHE_CONFIG.CONFIG.staleTime,
    gcTime: CACHE_CONFIG.CONFIG.gcTime,
  });
};

export const useRefreshLlmCatalog = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  return useApiMutation({
    mutationFn: async () => {
      const response = await refreshLlmCatalogApiAdminSettingsLlmCatalogRefreshPost({
        client: apiClient,
      });
      if (!response.data) {
        throw new ClientCodedError(CLIENT_ERROR_CODE.SETTINGS_CATALOG_REFRESH_RESPONSE_MISSING, undefined, {
          responseDataPresent: false,
        });
      }
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("settings.messages.llmCatalogRefreshError"),
      dedupeScope: "llm-catalog-refresh",
      reasonSpecificOperationMessage: "client-coded",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    successMessage: t("settings.messages.llmCatalogRefreshSuccess"),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.LLM_CATALOG_STATUS });
    },
  });
};
