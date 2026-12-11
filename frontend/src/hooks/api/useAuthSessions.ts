import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import { apiClient } from "@/lib/api-client";
import { listSessionsAuthSessionsGet, revokeSessionAuthSessionsAuthSessionIdDelete } from "@/types/api/sdk.gen";
import type { AuthSessionsResponse } from "@/types/api/types.gen";
import type { AuthSessionId } from "@/types/semantic-types.gen";
import { useApiMutation } from "./useApiMutation";
import { useApiQuery } from "./useApiQuery";

interface UseAuthSessionsOptions {
  enabled?: boolean;
}

export const useAuthSessions = ({ enabled = true }: UseAuthSessionsOptions = {}) => {
  return useApiQuery<AuthSessionsResponse>({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: CACHE_KEYS.AUTH_SESSIONS,
    queryFn: async () => {
      const response = await listSessionsAuthSessionsGet({ client: apiClient });
      return response.data!;
    },
    staleTime: CACHE_CONFIG.AUTH_SESSIONS.staleTime,
    gcTime: CACHE_CONFIG.AUTH_SESSIONS.gcTime,
    enabled,
  });
};

export const useRevokeAuthSession = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  return useApiMutation<void, unknown, AuthSessionId>({
    mutationFn: async (authSessionId) => {
      await revokeSessionAuthSessionsAuthSessionIdDelete({
        client: apiClient,
        path: { auth_session_id: authSessionId },
      });
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("userSettings.sessions.errors.revokeFailed"),
      dedupeScope: "auth-session-revoke",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.AUTH_SESSIONS });
    },
    successMessage: t("userSettings.sessions.messages.revoked"),
  });
};
