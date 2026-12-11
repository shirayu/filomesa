import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { apiClient } from "@/lib/api-client";
import { ADMIN_MEDIA_LIST_DEFAULT_LIMIT } from "@/types/api/contracts.gen";
import {
  deleteAdminMediaOrphansApiAdminMediaOrphansDeletionsPost,
  listAdminMediaOrphansApiAdminMediaOrphansGet,
} from "@/types/api/sdk.gen";
import type { AdminMediaDeleteOrphansRequest } from "@/types/api/types.gen";

export interface UseAdminMediaOrphansOptions {
  limit?: number;
  cursor?: string | null;
}

export const useAdminMediaOrphans = ({
  limit = ADMIN_MEDIA_LIST_DEFAULT_LIMIT,
  cursor,
}: UseAdminMediaOrphansOptions = {}) => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [...CACHE_KEYS.ADMIN_MEDIA_ORPHANS, { limit, cursor }],
    queryFn: async () => {
      const response = await listAdminMediaOrphansApiAdminMediaOrphansGet({
        client: apiClient,
        query: { limit, cursor: cursor ?? undefined },
      });
      return response.data;
    },
  });
};

export const useDeleteAdminMediaOrphans = () => {
  const queryClient = useQueryClient();
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async (body: AdminMediaDeleteOrphansRequest) => {
      const response = await deleteAdminMediaOrphansApiAdminMediaOrphansDeletionsPost({
        client: apiClient,
        body,
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "media",
      operationMessage: t("admin.media.operationErrors.deleteOrphans"),
      dedupeScope: "admin-media-delete-orphans",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: (data) => {
      if (!data?.dry_run) {
        void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.ADMIN_MEDIA_ORPHANS });
      }
    },
  });
};
