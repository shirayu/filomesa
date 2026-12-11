import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { apiClient } from "@/lib/api-client";
import {
  createUserApiAdminUsersPost,
  deleteUserApiAdminUsersUserIdDelete,
  listUsersApiAdminUsersGet,
  resetUserPasswordApiAdminUsersUserIdPasswordPut,
  updateUserApiAdminUsersUserIdPut,
} from "@/types/api/sdk.gen";
import type { CreateUserRequestWritable, ResetUserPasswordRequest, UpdateUserRequest } from "@/types/api/types.gen";
import type { UserId } from "@/types/semantic-types.gen";
import { useApiMutation } from "./useApiMutation";
import { useApiQuery } from "./useApiQuery";

export const useUsers = ({ page, limit }: { page: number; limit: number }) => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [CACHE_KEYS.USERS, page, limit],
    queryFn: async () => {
      const response = await listUsersApiAdminUsersGet({
        client: apiClient,
        query: { page, limit },
      });
      return response.data;
    },
  });
};

export const useCreateUser = () => {
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async (data: CreateUserRequestWritable) => {
      const response = await createUserApiAdminUsersPost({
        client: apiClient,
        body: data,
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("users.errors.createFailed"),
      dedupeScope: "user-create",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    successMessage: "User created successfully",
  });
};

export const useUpdateUser = () => {
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async ({ id, ...data }: { id: UserId } & UpdateUserRequest) => {
      const response = await updateUserApiAdminUsersUserIdPut({
        client: apiClient,
        path: { user_id: id },
        body: data,
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("users.errors.updateFailed"),
      dedupeScope: "user-update",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    successMessage: "User updated successfully",
  });
};

export const useResetUserPassword = () => {
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async ({ id, password }: { id: UserId } & ResetUserPasswordRequest) => {
      const response = await resetUserPasswordApiAdminUsersUserIdPasswordPut({
        client: apiClient,
        path: { user_id: id },
        body: { password },
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("users.errors.resetPasswordFailed"),
      dedupeScope: "user-password-reset",
    },
    authRecoveryPolicy: { mode: "disabled" },
    successMessage: t("users.reset.success"),
  });
};

export const useDeleteUser = () => {
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async (id: UserId) => {
      await deleteUserApiAdminUsersUserIdDelete({
        client: apiClient,
        path: { user_id: id },
      });
    },
    failurePolicy: {
      kind: "report",
      source: "settings",
      operationMessage: t("users.errors.deleteFailed"),
      dedupeScope: "user-delete",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    successMessage: "User deleted successfully",
  });
};
