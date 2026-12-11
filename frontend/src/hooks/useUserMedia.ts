import { CACHE_KEYS } from "@/constants/cache";
import { USER_MEDIA_PAGE_SIZE } from "@/constants/pagination";
import { useApiInfiniteQuery } from "@/hooks/api/useApiInfiniteQuery";
import { apiClient } from "@/lib/api-client";
import { listUserMediaApiMediaGet } from "@/types/api/sdk.gen";
import type { MediaListResponse, MediaPurpose, MediaSortOrder, UserMediaItemStatus } from "@/types/api/types.gen";

export interface UseUserMediaOptions {
  status?: UserMediaItemStatus | null;
  purpose?: MediaPurpose | null;
  sort?: MediaSortOrder;
  limit?: number;
  enabled?: boolean;
}

export function useUserMedia({
  status,
  purpose,
  sort = "created_desc",
  limit = USER_MEDIA_PAGE_SIZE,
  enabled = true,
}: UseUserMediaOptions = {}) {
  const query = useApiInfiniteQuery<MediaListResponse>({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: [...CACHE_KEYS.USER_MEDIA, { status, purpose, sort, limit }],
    enabled,
    initialPageParam: undefined,
    queryFn: async (pageParam) => {
      const cursor = typeof pageParam === "string" ? pageParam : undefined;
      const response = await listUserMediaApiMediaGet({
        client: apiClient,
        query: { status: status ?? undefined, purpose: purpose ?? undefined, sort, limit, cursor },
      });
      if (!response.data) throw new Error("Failed to fetch media");
      return response.data;
    },
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
  });

  const items = query.data?.pages.flatMap((page) => page.items) ?? [];
  const lastSummary = query.data?.pages.at(-1)?.summary;

  return {
    items,
    summary: lastSummary,
    isLoading: query.isLoading,
    error: query.error,
    fetchNextPage: query.fetchNextPage,
    hasNextPage: query.hasNextPage,
    isFetchingNextPage: query.isFetchingNextPage,
    refetch: query.refetch,
  };
}
