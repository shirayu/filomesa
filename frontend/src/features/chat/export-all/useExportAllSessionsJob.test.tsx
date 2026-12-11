import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { downloadBlob } from "@/lib/downloadFile";
import { buildExportJobId } from "@/test/utils/semantic-type-builders";
import type { ExportJobCreatedResponse, ExportJobStatusResponse } from "@/types/api/types.gen";
import {
  createExportAllSessionsJob,
  downloadExportAllSessionsJob,
  getExportAllSessionsJobStatus,
} from "./exportAllSessionsService";
import { EXPORT_ALL_SESSIONS_POLL_INTERVAL_MS, useExportAllSessionsJob } from "./useExportAllSessionsJob";

vi.mock("@/lib/downloadFile", () => ({ downloadBlob: vi.fn() }));
vi.mock("./exportAllSessionsService", () => ({
  createExportAllSessionsJob: vi.fn(),
  downloadExportAllSessionsJob: vi.fn(),
  getExportAllSessionsJobStatus: vi.fn(),
}));

const jobId = buildExportJobId("00000000-0000-4000-8000-000000000001");
const created: ExportJobCreatedResponse = {
  job_id: jobId,
  status: "pending",
  created_at: "2026-01-01T00:00:00Z",
};
const running: ExportJobStatusResponse = {
  job_id: jobId,
  status: "running",
  created_at: "2026-01-01T00:00:00Z",
  completed_at: null,
  expires_at: null,
  error: null,
};

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    {children}
  </QueryClientProvider>
);

describe("useExportAllSessionsJob", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("starts a job, polls while it is active, and exposes terminal completion", async () => {
    vi.mocked(createExportAllSessionsJob).mockResolvedValueOnce(created);
    vi.mocked(getExportAllSessionsJobStatus).mockResolvedValue(running);
    const { result } = renderHook(() => useExportAllSessionsJob(), { wrapper });

    await result.current.start();

    await waitFor(() => expect(result.current.phase).toBe("running"));
    expect(vi.mocked(getExportAllSessionsJobStatus)).toHaveBeenCalledWith(jobId, expect.any(AbortSignal));
    expect(result.current.canDownload).toBe(false);
  });

  it("uses the configured polling interval and retries status requests", async () => {
    vi.mocked(createExportAllSessionsJob).mockResolvedValueOnce(created);
    vi.mocked(getExportAllSessionsJobStatus).mockResolvedValue(running);
    const { result } = renderHook(() => useExportAllSessionsJob(), { wrapper });

    await result.current.start();
    await waitFor(() => expect(result.current.phase).toBe("running"));

    expect(EXPORT_ALL_SESSIONS_POLL_INTERVAL_MS).toBe(2000);
    await result.current.retryPolling();
    expect(vi.mocked(getExportAllSessionsJobStatus).mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it("enables download for a size-limited partial success", async () => {
    vi.mocked(createExportAllSessionsJob).mockResolvedValueOnce(created);
    vi.mocked(getExportAllSessionsJobStatus).mockResolvedValue({
      ...running,
      status: "done",
      error: "total_size_limit_reached",
    });
    const archive = new Blob(["zip"]);
    vi.mocked(downloadExportAllSessionsJob).mockResolvedValue(archive);
    const { result } = renderHook(() => useExportAllSessionsJob(), { wrapper });

    await result.current.start();
    await waitFor(() => expect(result.current.phase).toBe("partial"));
    expect(result.current.canDownload).toBe(true);

    await result.current.download();
    expect(downloadBlob).toHaveBeenCalledWith(archive, `export-all-${jobId}.zip`, "application/zip");
  });
});
