import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { buildByteSize, buildOperationId, buildOrphanCandidateId } from "@/test/utils/semantic-type-builders";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import type { AdminMediaOperationResponse, AdminMediaOrphanListResponse } from "@/types/api/types.gen";
import { useAdminMediaOrphans, useDeleteAdminMediaOrphans } from "./useAdminMediaOrphans";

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

const mockListOrphans = vi.fn();
const mockDeleteOrphans = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  listAdminMediaOrphansApiAdminMediaOrphansGet: (...args: unknown[]) => mockListOrphans(...args),
  deleteAdminMediaOrphansApiAdminMediaOrphansDeletionsPost: (...args: unknown[]) => mockDeleteOrphans(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("useAdminMediaOrphans", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures the list query", async () => {
    const response: AdminMediaOrphanListResponse = { items: [], next_cursor: null, scanned_count: 0, truncated: false };
    mockListOrphans.mockResolvedValue({ data: response });
    const configCapture = createTestConfigCapture<{ queryFn: () => Promise<AdminMediaOrphanListResponse> }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);

    renderHook(() => useAdminMediaOrphans({ limit: 25 }));
    const config = configCapture.get();

    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockListOrphans).toHaveBeenCalledWith({
      client: { name: "api-client" },
      query: { limit: 25, cursor: undefined },
    });
  });

  it("invalidates the orphans cache after a non-dry-run delete", async () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (body: unknown) => Promise<AdminMediaOperationResponse>;
      failurePolicy: unknown;
      onSuccess: (data: AdminMediaOperationResponse) => void;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    const result: AdminMediaOperationResponse = {
      operation_id: buildOperationId(),
      operation_kind: "delete_orphaned_storage",
      dry_run: false,
      matched_count: 1,
      deleted_count: 1,
      skipped_count: 0,
      failed_count: 0,
      total_size_bytes: buildByteSize(10),
      items: [],
    };
    mockDeleteOrphans.mockResolvedValue({ data: result });

    renderHook(() => useDeleteAdminMediaOrphans());
    const config = configCapture.get();

    expect(config.failurePolicy).toEqual({
      kind: "report",
      source: "media",
      operationMessage: "Failed to delete storage orphans",
      dedupeScope: "admin-media-delete-orphans",
    });
    await expect(config.mutationFn({ orphan_candidate_ids: [buildOrphanCandidateId()] })).resolves.toEqual(result);
    config.onSuccess(result);
    expect(mockInvalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.ADMIN_MEDIA_ORPHANS });
  });
});
