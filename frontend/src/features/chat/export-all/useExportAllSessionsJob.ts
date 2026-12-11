import { useCallback, useState } from "react";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { downloadBlob } from "@/lib/downloadFile";
import type { ExportJobStatusResponse } from "@/types/api/types.gen";
import type { ExportJobId } from "@/types/semantic-types.gen";
import {
  createExportAllSessionsJob,
  downloadExportAllSessionsJob,
  getExportAllSessionsJobStatus,
} from "./exportAllSessionsService";

export const EXPORT_ALL_SESSIONS_POLL_INTERVAL_MS = 2000;
const EXPORT_ALL_SESSIONS_POLL_RETRY_COUNT = 3;

export type ExportAllSessionsJobPhase =
  | "idle"
  | "starting"
  | "pending"
  | "running"
  | "done"
  | "partial"
  | "failed"
  | "polling-error";

const getExportAllSessionsJobPhase = ({
  isStarting,
  hasPollingError,
  status,
  jobId,
}: {
  isStarting: boolean;
  hasPollingError: boolean;
  status: ExportJobStatusResponse | null;
  jobId: ExportJobId | null;
}): ExportAllSessionsJobPhase => {
  if (isStarting) return "starting";
  if (hasPollingError) return "polling-error";
  if (status?.status === "done") return status.error ? "partial" : "done";
  if (status?.status === "failed") return "failed";
  if (status?.status === "running") return "running";
  return jobId ? "pending" : "idle";
};

export const useExportAllSessionsJob = () => {
  const [jobId, setJobId] = useState<ExportJobId | null>(null);
  const startMutation = useApiMutation({
    mutationFn: createExportAllSessionsJob,
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
  });
  const statusQuery = useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: jobId ? CACHE_KEYS.EXPORT_ALL_SESSION_JOB(jobId) : ["chat", "export-all-sessions", "idle"],
    queryFn: (signal) => {
      if (!jobId) {
        throw new Error("Export job ID is required");
      }
      return getExportAllSessionsJobStatus(jobId, signal);
    },
    enabled: jobId !== null,
    retry: EXPORT_ALL_SESSIONS_POLL_RETRY_COUNT,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "done" || status === "failed" ? false : EXPORT_ALL_SESSIONS_POLL_INTERVAL_MS;
    },
  });

  const start = useCallback(async () => {
    if (startMutation.isPending) return null;
    setJobId(null);
    startMutation.reset();
    const created = await startMutation.mutateAsync();
    setJobId(created.job_id);
    return created;
  }, [startMutation]);

  const download = useCallback(async () => {
    if (!jobId || statusQuery.data?.status !== "done") {
      throw new Error("Export job is not ready for download");
    }
    const archive = await downloadExportAllSessionsJob(jobId);
    downloadBlob(archive, `export-all-${jobId}.zip`, "application/zip");
  }, [jobId, statusQuery.data?.status]);

  const status: ExportJobStatusResponse | null = statusQuery.data ?? null;
  const phase = getExportAllSessionsJobPhase({
    isStarting: startMutation.isPending,
    hasPollingError: Boolean(statusQuery.error),
    status,
    jobId,
  });

  return {
    jobId,
    status,
    phase,
    start,
    download,
    retryPolling: statusQuery.refetch,
    startError: startMutation.error,
    pollingError: statusQuery.error,
    isStarting: startMutation.isPending,
    isBusy: startMutation.isPending || phase === "pending" || phase === "running",
    canDownload: status?.status === "done",
  };
};
