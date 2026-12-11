import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { apiClient } from "@/lib/api-client";
import { ADMIN_MEDIA_LIST_DEFAULT_LIMIT } from "@/types/api/contracts.gen";
import {
  deleteAdminMediaAssetsApiAdminMediaAssetsDeletionsPost,
  listAdminMediaAssetsApiAdminMediaAssetsGet,
  retryAdminMediaDeletingAssetsApiAdminMediaAssetsDeletionsRetryPost,
} from "@/types/api/sdk.gen";
import type { AdminMediaAssetOperationRequest, AdminMediaCleanupStatus } from "@/types/api/types.gen";

export interface UseAdminMediaAssetsOptions {
  limit?: number;
  cursor?: string | null;
  cleanupStatus?: AdminMediaCleanupStatus | null;
}

export const useAdminMediaAssets = ({
  limit = ADMIN_MEDIA_LIST_DEFAULT_LIMIT,
  cursor,
  cleanupStatus,
}: UseAdminMediaAssetsOptions = {}) => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [...CACHE_KEYS.ADMIN_MEDIA_ASSETS, { limit, cursor, cleanupStatus }],
    queryFn: async () => {
      const response = await listAdminMediaAssetsApiAdminMediaAssetsGet({
        client: apiClient,
        query: { limit, cursor: cursor ?? undefined, cleanup_status: cleanupStatus ?? undefined },
      });
      return response.data;
    },
  });
};

export const useDeleteAdminMediaAssets = () => {
  const queryClient = useQueryClient();
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async (body: AdminMediaAssetOperationRequest) => {
      const response = await deleteAdminMediaAssetsApiAdminMediaAssetsDeletionsPost({
        client: apiClient,
        body,
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "media",
      operationMessage: t("admin.media.operationErrors.deleteAssets"),
      dedupeScope: "admin-media-delete-assets",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: (data) => {
      if (!data?.dry_run) {
        void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.ADMIN_MEDIA_ASSETS });
      }
    },
  });
};

export const useRetryAdminMediaDeletingAssets = () => {
  const queryClient = useQueryClient();
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async (body: AdminMediaAssetOperationRequest) => {
      const response = await retryAdminMediaDeletingAssetsApiAdminMediaAssetsDeletionsRetryPost({
        client: apiClient,
        body,
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "media",
      operationMessage: t("admin.media.operationErrors.retryDeleting"),
      dedupeScope: "admin-media-retry-deleting",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: (data) => {
      if (!data?.dry_run) {
        void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.ADMIN_MEDIA_ASSETS });
      }
    },
  });
};
