import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import {
  createApiFailure,
  createApiSuccess,
  createMockMediaItem,
  createMockMediaListResponse,
  createMockMediaReference,
} from "@/test/mocks/media";
import { buildByteSize, buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import * as apiSdk from "@/types/api/sdk.gen";
import { ClientCodedError } from "@/types/errors";
import {
  useCleanupMedia,
  useDeleteMedia,
  useDeletePendingMedia,
  useMediaReferences,
  useUserMedia,
} from "./useUserMedia";

// Mock API client SDK functions
vi.mock("@/types/api/sdk.gen", () => ({
  listUserMediaApiMediaGet: vi.fn(),
  getMediaReferencesApiMediaAssetsMediaAssetIdReferencesGet: vi.fn(),
  deleteUserMediaApiMediaDeletionsPost: vi.fn(),
  deletePendingMediaApiMediaPendingDeletionsPost: vi.fn(),
  cleanupUserMediaApiMediaCleanupPost: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {},
}));

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
};

describe("useUserMedia hooks", () => {
  const MEDIA_DELETE_EMPTY_RESPONSE_CODE = "error.client.media.deleteEmptyResponse";
  const MEDIA_CLEANUP_EMPTY_RESPONSE_CODE = "error.client.media.cleanupEmptyResponse";

  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
  });

  describe("useUserMedia", () => {
    it("should fetch items and summary, and configure infinite query next page param", async () => {
      const mockListUserMedia = vi.mocked(apiSdk.listUserMediaApiMediaGet);
      mockListUserMedia.mockResolvedValue(
        createApiSuccess(
          createMockMediaListResponse({
            items: [createMockMediaItem({ display_name: "file.jpg" })],
            summary: { total_source_size_bytes: buildByteSize(100) },
            next_cursor: "page-2-cursor",
          }),
        ),
      );

      const { result } = renderHook(() => useUserMedia({ status: "in_use" }), {
        wrapper: createWrapper(queryClient),
      });

      await waitFor(() => {
        expect(result.current.isLoading).toBe(false);
      });

      expect(result.current.items).toEqual([createMockMediaItem({ display_name: "file.jpg" })]);
      expect(result.current.summary?.total_source_size_bytes).toBe(buildByteSize(100));
      expect(mockListUserMedia).toHaveBeenCalledWith(
        expect.objectContaining({
          query: { status: "in_use", purpose: undefined, sort: "created_desc", limit: 50, cursor: undefined },
        }),
      );
    });

    it("should handle failure in API call", async () => {
      const mockListUserMedia = vi.mocked(apiSdk.listUserMediaApiMediaGet);
      mockListUserMedia.mockResolvedValue(createApiFailure("API Error"));

      const { result } = renderHook(() => useUserMedia(), {
        wrapper: createWrapper(queryClient),
      });

      await act(async () => {
        await Promise.resolve();
      });

      expect(result.current.error).toBeDefined();
    });

    it("should handle paginated fetch next page using next_cursor", async () => {
      const mockListUserMedia = vi.mocked(apiSdk.listUserMediaApiMediaGet);

      // Page 1 response
      mockListUserMedia.mockResolvedValueOnce(
        createApiSuccess(
          createMockMediaListResponse({
            items: [createMockMediaItem({ display_name: "file1.jpg" })],
            next_cursor: "page-2-cursor",
          }),
        ),
      );

      // Page 2 response
      mockListUserMedia.mockResolvedValueOnce(
        createApiSuccess(createMockMediaListResponse({ items: [createMockMediaItem({ display_name: "file2.jpg" })] })),
      );

      const { result } = renderHook(() => useUserMedia(), {
        wrapper: createWrapper(queryClient),
      });

      // Wait for page 1
      await waitFor(() => {
        expect(result.current.isLoading).toBe(false);
      });

      expect(result.current.items).toHaveLength(1);
      expect(result.current.hasNextPage).toBe(true);

      // Fetch page 2
      act(() => {
        result.current.fetchNextPage();
      });

      // Wait for page 2 load
      await waitFor(() => {
        expect(result.current.isFetchingNextPage).toBe(false);
      });

      expect(result.current.items).toHaveLength(2);
      expect(result.current.items[1].display_name).toBe("file2.jpg");
      expect(result.current.hasNextPage).toBe(false); // next_cursor was null
    });
  });

  describe("useMediaReferences", () => {
    it("should fetch media references", async () => {
      const mockGetMediaReferences = vi.mocked(apiSdk.getMediaReferencesApiMediaAssetsMediaAssetIdReferencesGet);
      const reference = createMockMediaReference();
      mockGetMediaReferences.mockResolvedValue(createApiSuccess({ items: [reference] }));

      const mediaAssetId = buildMediaAssetId("asset-1");
      const { result } = renderHook(() => useMediaReferences(mediaAssetId), {
        wrapper: createWrapper(queryClient),
      });

      await waitFor(() => {
        expect(result.current.isLoading).toBe(false);
      });

      expect(result.current.data).toEqual([reference]);
      expect(mockGetMediaReferences).toHaveBeenCalledWith(
        expect.objectContaining({
          path: { media_asset_id: mediaAssetId },
        }),
      );
    });

    it("should throw error if API fails", async () => {
      const mockGetMediaReferences = vi.mocked(apiSdk.getMediaReferencesApiMediaAssetsMediaAssetIdReferencesGet);
      mockGetMediaReferences.mockResolvedValue(createApiFailure("References failed"));

      const { result } = renderHook(() => useMediaReferences(buildMediaAssetId("asset-1")), {
        wrapper: createWrapper(queryClient),
      });

      await act(async () => {
        await Promise.resolve();
      });

      expect(result.current.error).toBeDefined();
    });
  });

  describe("mutations and cache invalidation", () => {
    it("useDeleteMedia should call API and invalidate USER_MEDIA cache on success", async () => {
      const mockDeleteMedia = vi.mocked(apiSdk.deleteUserMediaApiMediaDeletionsPost);
      mockDeleteMedia.mockResolvedValue(createApiSuccess({ deleted_asset_ids: [buildMediaAssetId("asset-1")] }));

      const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

      const { result } = renderHook(() => useDeleteMedia(), {
        wrapper: createWrapper(queryClient),
      });

      let mutateResult: unknown;
      await act(async () => {
        mutateResult = await result.current.mutateAsync([buildMediaAssetId("asset-1")]);
      });

      expect(mutateResult).toEqual({ deleted_asset_ids: [buildMediaAssetId("asset-1")] });
      expect(mockDeleteMedia).toHaveBeenCalledWith(
        expect.objectContaining({
          body: { media_asset_ids: [buildMediaAssetId("asset-1")] },
        }),
      );
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.USER_MEDIA });
    });

    it("useDeletePendingMedia should call API and invalidate USER_MEDIA cache on success", async () => {
      const mockDeletePendingMedia = vi.mocked(apiSdk.deletePendingMediaApiMediaPendingDeletionsPost);
      mockDeletePendingMedia.mockResolvedValue(createApiSuccess({ deleted_asset_ids: [buildMediaAssetId("asset-1")] }));

      const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

      const { result } = renderHook(() => useDeletePendingMedia(), {
        wrapper: createWrapper(queryClient),
      });

      let mutateResult: unknown;
      await act(async () => {
        mutateResult = await result.current.mutateAsync([buildMediaAssetId("asset-1")]);
      });

      expect(mutateResult).toEqual({ deleted_asset_ids: [buildMediaAssetId("asset-1")] });
      expect(mockDeletePendingMedia).toHaveBeenCalledWith(
        expect.objectContaining({
          body: { media_asset_ids: [buildMediaAssetId("asset-1")] },
        }),
      );
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.USER_MEDIA });
    });

    it("useCleanupMedia should call API and invalidate USER_MEDIA cache on success", async () => {
      const mockCleanupMedia = vi.mocked(apiSdk.cleanupUserMediaApiMediaCleanupPost);
      mockCleanupMedia.mockResolvedValue(createApiSuccess({ deleted_count: 5, skipped_count: 0, next_cursor: null }));

      const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

      const { result } = renderHook(() => useCleanupMedia(), {
        wrapper: createWrapper(queryClient),
      });

      let mutateResult: unknown;
      await act(async () => {
        mutateResult = await result.current.mutateAsync(true);
      });

      expect(mutateResult).toEqual({ deleted_count: 5, skipped_count: 0, next_cursor: null });
      expect(mockCleanupMedia).toHaveBeenCalledWith(
        expect.objectContaining({
          body: { delete_expired_pending: true },
        }),
      );
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.USER_MEDIA });
    });

    it("useDeleteMedia should reject an empty response with the closed delete client code", async () => {
      const mockDeleteMedia = vi.mocked(apiSdk.deleteUserMediaApiMediaDeletionsPost);
      mockDeleteMedia.mockResolvedValue(createApiFailure("Empty delete response"));
      const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

      const { result } = renderHook(() => useDeleteMedia(), {
        wrapper: createWrapper(queryClient),
      });

      const mutation = result.current.mutateAsync([buildMediaAssetId("asset-1")]);
      await expect(mutation).rejects.toMatchObject({
        code: MEDIA_DELETE_EMPTY_RESPONSE_CODE,
        context: { assetIdCount: 1 },
      });
      await expect(mutation).rejects.toBeInstanceOf(ClientCodedError);
      expect(invalidateSpy).not.toHaveBeenCalled();
    });

    it("useDeletePendingMedia should share the closed delete client code for an empty response", async () => {
      const mockDeletePendingMedia = vi.mocked(apiSdk.deletePendingMediaApiMediaPendingDeletionsPost);
      mockDeletePendingMedia.mockResolvedValue(createApiFailure("Empty pending delete response"));
      const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

      const { result } = renderHook(() => useDeletePendingMedia(), {
        wrapper: createWrapper(queryClient),
      });

      await expect(result.current.mutateAsync([buildMediaAssetId("asset-1")])).rejects.toMatchObject({
        code: MEDIA_DELETE_EMPTY_RESPONSE_CODE,
        context: { assetIdCount: 1 },
      });
      expect(invalidateSpy).not.toHaveBeenCalled();
    });

    it("useCleanupMedia should reject an empty response with the closed cleanup client code", async () => {
      const mockCleanupMedia = vi.mocked(apiSdk.cleanupUserMediaApiMediaCleanupPost);
      mockCleanupMedia.mockResolvedValue(createApiFailure("Empty cleanup response"));
      const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

      const { result } = renderHook(() => useCleanupMedia(), {
        wrapper: createWrapper(queryClient),
      });

      await expect(result.current.mutateAsync(true)).rejects.toMatchObject({
        code: MEDIA_CLEANUP_EMPTY_RESPONSE_CODE,
        context: { deleteExpiredPending: true },
      });
      expect(invalidateSpy).not.toHaveBeenCalled();
    });
  });
});
