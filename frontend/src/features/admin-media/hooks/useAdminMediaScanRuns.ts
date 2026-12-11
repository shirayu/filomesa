import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { apiClient } from "@/lib/api-client";
import { ADMIN_MEDIA_LIST_DEFAULT_LIMIT } from "@/types/api/contracts.gen";
import {
  createAdminMediaScanRunApiAdminMediaScanRunsPost,
  getAdminMediaScanRunApiAdminMediaScanRunsScanRunIdGet,
  listAdminMediaScanRunsApiAdminMediaScanRunsGet,
} from "@/types/api/sdk.gen";
import type { AdminMediaCreateScanRunRequest } from "@/types/api/types.gen";
import type { ScanRunId } from "@/types/semantic-types.gen";

export interface UseAdminMediaScanRunsOptions {
  limit?: number;
  cursor?: string | null;
}

export const useAdminMediaScanRuns = ({
  limit = ADMIN_MEDIA_LIST_DEFAULT_LIMIT,
  cursor,
}: UseAdminMediaScanRunsOptions = {}) => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [...CACHE_KEYS.ADMIN_MEDIA_SCAN_RUNS, { limit, cursor }],
    queryFn: async () => {
      const response = await listAdminMediaScanRunsApiAdminMediaScanRunsGet({
        client: apiClient,
        query: { limit, cursor: cursor ?? undefined },
      });
      return response.data;
    },
  });
};

export const useAdminMediaScanRun = (scanRunId: ScanRunId | null) => {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [...CACHE_KEYS.ADMIN_MEDIA_SCAN_RUNS, "detail", scanRunId],
    queryFn: async () => {
      if (!scanRunId) return null;
      const response = await getAdminMediaScanRunApiAdminMediaScanRunsScanRunIdGet({
        client: apiClient,
        path: { scan_run_id: scanRunId },
      });
      return response.data;
    },
    enabled: Boolean(scanRunId),
  });
};

export const useCreateAdminMediaScanRun = () => {
  const queryClient = useQueryClient();
  const { t } = useTranslation();
  return useApiMutation({
    mutationFn: async (body: AdminMediaCreateScanRunRequest) => {
      const response = await createAdminMediaScanRunApiAdminMediaScanRunsPost({
        client: apiClient,
        body,
      });
      return response.data;
    },
    failurePolicy: {
      kind: "report",
      source: "media",
      operationMessage: t("admin.media.operationErrors.runScan"),
      dedupeScope: "admin-media-run-scan",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.ADMIN_MEDIA_SCAN_RUNS });
    },
  });
};
