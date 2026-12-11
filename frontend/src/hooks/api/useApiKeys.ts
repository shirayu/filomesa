import { useTranslation } from "react-i18next";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import { apiClient } from "@/lib/api-client";
import {
  createApiKeyAuthKeysPost,
  deactivateApiKeyAuthKeysApiKeyIdDelete,
  getApiKeyScopesAuthKeysScopesGet,
  listAllApiKeysApiAdminKeysGet,
  listApiKeysAuthKeysGet,
} from "@/types/api/sdk.gen";
import type { ApiKeyCreateRequest } from "@/types/api/types.gen";
import type { ApiKeyId } from "@/types/semantic-types.gen";
import { useApiMutation } from "./useApiMutation";
import { useApiQuery } from "./useApiQuery";

export const useApiKeys = () => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [CACHE_KEYS.API_KEYS],
    queryFn: async () => {
      const response = await listApiKeysAuthKeysGet({
        client: apiClient,
      });
      return response.data;
    },
    staleTime: CACHE_CONFIG.API_KEYS.staleTime,
    gcTime: CACHE_CONFIG.API_KEYS.gcTime,
  });
};

export const useAllApiKeys = () => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [CACHE_KEYS.API_KEYS, "all"],
    queryFn: async () => {
      const response = await listAllApiKeysApiAdminKeysGet({
        client: apiClient,
      });
      return response.data;
    },
    staleTime: CACHE_CONFIG.API_KEYS.staleTime,
    gcTime: CACHE_CONFIG.API_KEYS.gcTime,
    enabled: true, // Enable the query
  });
};

export const useCreateApiKey = () => {
  const { t } = useTranslation();
  return useApiMutation({
    failurePolicy: {
      kind: "report",
      source: "auth",
      operationMessage: t("apiKeys.errors.createFailed"),
      dedupeScope: "api-key-create",
    },
    authRecoveryPolicy: { mode: "disabled" },
    mutationFn: async (request: ApiKeyCreateRequest) => {
      const response = await createApiKeyAuthKeysPost({
        client: apiClient,
        body: request,
      });
      return response.data;
    },
    successMessage: "API key created successfully",
  });
};

export const useDeactivateApiKey = () => {
  const { t } = useTranslation();
  return useApiMutation({
    failurePolicy: {
      kind: "report",
      source: "auth",
      operationMessage: t("apiKeys.errors.deactivateFailed"),
      dedupeScope: "api-key-deactivate",
    },
    authRecoveryPolicy: { mode: "disabled" },
    mutationFn: async (apiKeyId: ApiKeyId) => {
      await deactivateApiKeyAuthKeysApiKeyIdDelete({
        client: apiClient,
        path: { api_key_id: apiKeyId },
      });
    },
    successMessage: "API key deactivated successfully",
  });
};

interface UseApiKeyScopesOptions {
  enabled?: boolean;
}

export const useApiKeyScopes = ({ enabled = true }: UseApiKeyScopesOptions = {}) => {
  const { t } = useTranslation();
  return useApiQuery({
    failurePolicy: {
      kind: "notify",
      source: "auth",
      operationMessage: t("apiKeys.messages.loadError"),
      dedupeScope: "api-key-scopes-load",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [CACHE_KEYS.API_KEY_SCOPES],
    queryFn: async () => {
      const response = await getApiKeyScopesAuthKeysScopesGet({
        client: apiClient,
      });
      return response.data;
    },
    staleTime: CACHE_CONFIG.API_KEYS.staleTime,
    gcTime: CACHE_CONFIG.API_KEYS.gcTime,
    enabled,
  });
};
