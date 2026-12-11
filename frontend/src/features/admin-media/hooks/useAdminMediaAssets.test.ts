import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { buildByteSize, buildOperationId } from "@/test/utils/semantic-type-builders";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import type { AdminMediaAssetListResponse, AdminMediaOperationResponse } from "@/types/api/types.gen";
import {
  useAdminMediaAssets,
  useDeleteAdminMediaAssets,
  useRetryAdminMediaDeletingAssets,
} from "./useAdminMediaAssets";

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

const mockListAssets = vi.fn();
const mockDeleteAssets = vi.fn();
const mockRetryDeleting = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  listAdminMediaAssetsApiAdminMediaAssetsGet: (...args: unknown[]) => mockListAssets(...args),
  deleteAdminMediaAssetsApiAdminMediaAssetsDeletionsPost: (...args: unknown[]) => mockDeleteAssets(...args),
  retryAdminMediaDeletingAssetsApiAdminMediaAssetsDeletionsRetryPost: (...args: unknown[]) =>
    mockRetryDeleting(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("useAdminMediaAssets", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures the list query", async () => {
    const response: AdminMediaAssetListResponse = { items: [], next_cursor: null };
    mockListAssets.mockResolvedValue({ data: response });
    const configCapture = createTestConfigCapture<{
      queryKey: unknown;
      queryFn: () => Promise<AdminMediaAssetListResponse>;
    }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);

    renderHook(() => useAdminMediaAssets({ limit: 25 }));
    const config = configCapture.get();

    expect(config.queryKey).toEqual([...CACHE_KEYS.ADMIN_MEDIA_ASSETS, { limit: 25, cursor: undefined }]);
    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockListAssets).toHaveBeenCalledWith({
      client: { name: "api-client" },
      query: { limit: 25, cursor: undefined },
    });
  });

  it("invalidates the assets cache after a non-dry-run delete", async () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (body: unknown) => Promise<AdminMediaOperationResponse>;
      failurePolicy: unknown;
      onSuccess: (data: AdminMediaOperationResponse) => void;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    const result: AdminMediaOperationResponse = {
      operation_id: buildOperationId(),
      operation_kind: "delete_assets",
      dry_run: false,
      matched_count: 1,
      deleted_count: 1,
      skipped_count: 0,
      failed_count: 0,
      total_size_bytes: buildByteSize(10),
      items: [],
    };
    mockDeleteAssets.mockResolvedValue({ data: result });

    renderHook(() => useDeleteAdminMediaAssets());
    const config = configCapture.get();

    expect(config.failurePolicy).toEqual({
      kind: "report",
      source: "media",
      operationMessage: "Failed to delete media assets",
      dedupeScope: "admin-media-delete-assets",
    });
    await expect(config.mutationFn({ media_asset_ids: ["asset-1"] })).resolves.toEqual(result);
    config.onSuccess(result);
    expect(mockInvalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.ADMIN_MEDIA_ASSETS });
  });

  it("does not invalidate the assets cache after a dry run", () => {
    const configCapture = createTestConfigCapture<{
      failurePolicy: unknown;
      onSuccess: (data: AdminMediaOperationResponse) => void;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);

    renderHook(() => useRetryAdminMediaDeletingAssets());
    const config = configCapture.get();

    expect(config.failurePolicy).toEqual({
      kind: "report",
      source: "media",
      operationMessage: "Failed to retry media deletion",
      dedupeScope: "admin-media-retry-deleting",
    });
    config.onSuccess({
      operation_id: buildOperationId(),
      operation_kind: "retry_deleting",
      dry_run: true,
      matched_count: 1,
      deleted_count: 0,
      skipped_count: 0,
      failed_count: 0,
      total_size_bytes: buildByteSize(0),
      items: [],
    });
    expect(mockInvalidateQueries).not.toHaveBeenCalled();
  });
});
