import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { useOptionalAuth } from "@/hooks/auth/useAuth";
import { downloadBlob } from "@/lib/downloadFile";
import type { ExportJobCreatedResponse, ExportJobListResponse, ExportJobStatusResponse } from "@/types/api/types.gen";
import type { ExportJobId, UserId } from "@/types/semantic-types.gen";
import {
  cancelExportAllSessionsJob,
  createExportAllSessionsJob,
  deleteExportAllSessionsJob,
  downloadExportAllSessionsJobWithFilename,
  listExportAllSessionsJobs,
} from "./exportAllSessionsService";

const EXPORT_JOBS_PAGE_LIMIT = 20;
const EXPORT_JOBS_POLL_INTERVAL_MS = 2000;

const ACTIVE_EXPORT_STATUSES = new Set(["pending", "running", "cancel_requested"]);

export const isActiveExportStatus = (status: ExportJobStatusResponse["status"]): boolean =>
  ACTIVE_EXPORT_STATUSES.has(status);

const getAnonymousQueryKey = () => ["exports", "anonymous"] as const;

export const useExportJobs = () => {
  const { user } = useOptionalAuth();
  const queryClient = useQueryClient();
  const previousUserIdRef = useRef<UserId | null>(null);
  const [pageIndex, setPageIndex] = useState(0);
  const userId = user?.id ?? null;
  const offset = pageIndex * EXPORT_JOBS_PAGE_LIMIT;
  const queryKey = userId ? [...CACHE_KEYS.EXPORT_JOBS(userId), offset] : [...getAnonymousQueryKey(), offset];

  useEffect(() => {
    const previousUserId = previousUserIdRef.current;
    if (previousUserId && previousUserId !== userId) {
      queryClient.removeQueries({ queryKey: CACHE_KEYS.EXPORT_JOBS(previousUserId) });
    }
    if (previousUserId !== userId) {
      setPageIndex(0);
    }
    previousUserIdRef.current = userId;
  }, [queryClient, userId]);

  const listQuery = useApiQuery<ExportJobListResponse>({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey,
    enabled: userId !== null,
    queryFn: (signal) => listExportAllSessionsJobs(offset, EXPORT_JOBS_PAGE_LIMIT, signal),
    placeholderData: (previousData, previousQuery) =>
      previousQuery?.queryKey[1] === userId ? previousData : undefined,
    refetchOnWindowFocus: true,
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? [];
      return items.some((job) => isActiveExportStatus(job.status)) ? EXPORT_JOBS_POLL_INTERVAL_MS : false;
    },
  });

  const jobs = listQuery.data?.items ?? [];
  const totalCount = listQuery.data?.total_count ?? 0;
  const totalPages = Math.max(Math.ceil(totalCount / EXPORT_JOBS_PAGE_LIMIT), 1);
  useEffect(() => {
    if (!listQuery.isPlaceholderData && !listQuery.isFetching && pageIndex >= totalPages) {
      setPageIndex(totalPages - 1);
    }
  }, [listQuery.isFetching, listQuery.isPlaceholderData, pageIndex, totalPages]);
  const resetToFirstPage = useCallback(() => {
    setPageIndex(0);
  }, []);

  const invalidateList = useCallback(() => {
    if (userId) {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.EXPORT_JOBS(userId) });
    }
  }, [queryClient, userId]);

  const createMutation = useApiMutation<ExportJobCreatedResponse>({
    mutationFn: createExportAllSessionsJob,
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: () => {
      resetToFirstPage();
      invalidateList();
    },
  });
  const cancelMutation = useApiMutation<ExportJobStatusResponse, unknown, ExportJobId>({
    mutationFn: cancelExportAllSessionsJob,
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: invalidateList,
  });
  const deleteMutation = useApiMutation<void, unknown, ExportJobId>({
    mutationFn: deleteExportAllSessionsJob,
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: invalidateList,
  });

  const download = useCallback(async (jobId: ExportJobId) => {
    const { archive, filename } = await downloadExportAllSessionsJobWithFilename(jobId);
    downloadBlob(archive, filename, "application/zip");
  }, []);

  return {
    jobs,
    isLoading: listQuery.isLoading,
    isFetching: listQuery.isFetching,
    page: pageIndex,
    totalPages,
    totalCount,
    onPageChange: setPageIndex,
    error: listQuery.error,
    refetch: listQuery.refetch,
    create: createMutation.mutateAsync,
    cancel: cancelMutation.mutateAsync,
    remove: deleteMutation.mutateAsync,
    download,
    isCreating: createMutation.isPending,
    cancellingJobId: cancelMutation.isPending ? cancelMutation.variables : null,
    deletingJobId: deleteMutation.isPending ? deleteMutation.variables : null,
  };
};
