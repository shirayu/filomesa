import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { apiClient } from "@/lib/api-client";
import {
  createProviderApiAdminProvidersPost,
  deleteProviderApiAdminProvidersProviderIdDelete,
  listProvidersApiAdminProvidersGet,
  updateProviderApiAdminProvidersProviderIdPut,
} from "@/types/api/sdk.gen";
import type { CreateProviderRequestWritable, UpdateProviderRequestWritable } from "@/types/api/types.gen";
import type { ProviderId } from "@/types/semantic-types.gen";
import { useApiMutation } from "./useApiMutation";
import { useApiQuery } from "./useApiQuery";

export interface UseProvidersOptions {
  enabled?: boolean;
}

export const useProviders = (includeInactive = true, options: UseProvidersOptions = {}) => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [...CACHE_KEYS.PROVIDERS, includeInactive],
    queryFn: async () => {
      const response = await listProvidersApiAdminProvidersGet({
        client: apiClient,
        query: { include_inactive: includeInactive },
      });
      return response.data;
    },
    enabled: options.enabled ?? true,
  });
};

export const useCreateProvider = () => {
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async (data: CreateProviderRequestWritable) => {
      const response = await createProviderApiAdminProvidersPost({
        client: apiClient,
        body: data,
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("providers.errors.createFailed"),
      dedupeScope: "provider-create",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    successMessage: "Provider created successfully",
  });
};

export const useUpdateProvider = () => {
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async ({ id, ...data }: { id: ProviderId } & UpdateProviderRequestWritable) => {
      const response = await updateProviderApiAdminProvidersProviderIdPut({
        client: apiClient,
        path: { provider_id: id },
        body: data,
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("providers.errors.updateFailed"),
      dedupeScope: "provider-update",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    successMessage: "Provider updated successfully",
  });
};

export const useDeleteProvider = () => {
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async (id: ProviderId) => {
      const response = await deleteProviderApiAdminProvidersProviderIdDelete({
        client: apiClient,
        path: { provider_id: id },
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("providers.errors.deleteFailed"),
      dedupeScope: "provider-delete",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    successMessage: "Provider deleted successfully",
  });
};
