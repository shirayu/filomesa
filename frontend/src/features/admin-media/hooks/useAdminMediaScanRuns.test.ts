import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { buildScanRunId, buildUserId } from "@/test/utils/semantic-type-builders";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import type { AdminMediaScanRunListResponse, AdminMediaScanRunResponse } from "@/types/api/types.gen";
import { useAdminMediaScanRun, useAdminMediaScanRuns, useCreateAdminMediaScanRun } from "./useAdminMediaScanRuns";

const mockUseApiQuery = vi.fn();
const mockUseApiMutation = vi.fn();
const mockInvalidateQueries = vi.fn();

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mockUseApiQuery(config),
}));

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: (config: unknown) => mockUseApiMutation(config),
}));

vi.mock("@tanstack/react-query", () => ({
  useQueryClient: () => ({ invalidateQueries: mockInvalidateQueries }),
}));

const mockListScanRuns = vi.fn();
const mockGetScanRun = vi.fn();
const mockCreateScanRun = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  listAdminMediaScanRunsApiAdminMediaScanRunsGet: (...args: unknown[]) => mockListScanRuns(...args),
  getAdminMediaScanRunApiAdminMediaScanRunsScanRunIdGet: (...args: unknown[]) => mockGetScanRun(...args),
  createAdminMediaScanRunApiAdminMediaScanRunsPost: (...args: unknown[]) => mockCreateScanRun(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("useAdminMediaScanRuns", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures the list query", async () => {
    const response: AdminMediaScanRunListResponse = { items: [], next_cursor: null };
    mockListScanRuns.mockResolvedValue({ data: response });
    const configCapture = createTestConfigCapture<{ queryFn: () => Promise<AdminMediaScanRunListResponse> }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);

    renderHook(() => useAdminMediaScanRuns({ limit: 10 }));
    const config = configCapture.get();

    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockListScanRuns).toHaveBeenCalledWith({
      client: { name: "api-client" },
      query: { limit: 10, cursor: undefined },
    });
  });

  it("skips fetching detail when scanRunId is null", async () => {
    const configCapture = createTestConfigCapture<{
      queryFn: () => Promise<AdminMediaScanRunResponse | null>;
      enabled: boolean;
    }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);

    renderHook(() => useAdminMediaScanRun(null));
    const config = configCapture.get();

    expect(config.enabled).toBe(false);
    await expect(config.queryFn()).resolves.toBeNull();
    expect(mockGetScanRun).not.toHaveBeenCalled();
  });

  it("invalidates the scan runs cache after creating a run", async () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (body: unknown) => Promise<AdminMediaScanRunResponse>;
      failurePolicy: unknown;
      onSuccess: () => void;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    const result: AdminMediaScanRunResponse = {
      scan_run_id: buildScanRunId("run-1"),
      actor_user_id: buildUserId("user-1"),
      status: "completed",
      criteria: {},
      summary: null,
      error_message: null,
      created_at: "2026-01-01T00:00:00Z",
      started_at: "2026-01-01T00:00:00Z",
      completed_at: "2026-01-01T00:00:00Z",
    };
    mockCreateScanRun.mockResolvedValue({ data: result });

    renderHook(() => useCreateAdminMediaScanRun());
    const config = configCapture.get();

    expect(config.failurePolicy).toEqual({
      kind: "report",
      source: "media",
      operationMessage: "Failed to start the storage integrity scan",
      dedupeScope: "admin-media-run-scan",
    });
    await expect(config.mutationFn({ reason: "routine scan" })).resolves.toEqual(result);
    config.onSuccess();
    expect(mockInvalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.ADMIN_MEDIA_SCAN_RUNS });
  });
});
