import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { apiClient } from "@/lib/api-client";
import { changePasswordApiUsersMePasswordPut, updateMeApiUsersMePut } from "@/types/api/sdk.gen";
import type { ChangePasswordRequest, UpdateMeRequest, UserResponse } from "@/types/api/types.gen";
import { useApiMutation } from "./useApiMutation";

export const useUpdateMe = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  return useApiMutation<UserResponse, unknown, UpdateMeRequest>({
    mutationFn: async (body) => {
      const response = await updateMeApiUsersMePut({ client: apiClient, body });
      return response.data!;
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("userSettings.account.errors.profileUpdateFailed"),
      dedupeScope: "account-profile-update",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: (user) => {
      queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    },
    successMessage: t("userSettings.account.messages.profileSaved"),
  });
};

export const useChangePassword = () => {
  const { t } = useTranslation();

  return useApiMutation<void, unknown, ChangePasswordRequest>({
    mutationFn: async (body) => {
      await changePasswordApiUsersMePasswordPut({ client: apiClient, body });
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("userSettings.account.errors.passwordChangeFailed"),
      dedupeScope: "account-password-change",
    },
    authRecoveryPolicy: { mode: "disabled" },
  });
};
