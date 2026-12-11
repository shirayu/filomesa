import { useQueryClient } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";

export { useUserMedia } from "@/hooks/useUserMedia";

import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { apiClient } from "@/lib/api-client";
import {
  cleanupUserMediaApiMediaCleanupPost,
  deletePendingMediaApiMediaPendingDeletionsPost,
  deleteUserMediaApiMediaDeletionsPost,
  getMediaReferencesApiMediaAssetsMediaAssetIdReferencesGet,
} from "@/types/api/sdk.gen";
import type { MediaCleanupResponse, MediaDeleteResponse } from "@/types/api/types.gen";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import type { MediaAssetId } from "@/types/semantic-types.gen";

export function useMediaReferences(mediaAssetId: MediaAssetId, options: { enabled?: boolean } = {}) {
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: CACHE_KEYS.MEDIA_REFERENCES(mediaAssetId),
    queryFn: async () => {
      const response = await getMediaReferencesApiMediaAssetsMediaAssetIdReferencesGet({
        client: apiClient,
        path: { media_asset_id: mediaAssetId },
      });
      if (!response.data) throw new Error("Failed to fetch media references");
      return response.data.items;
    },
    enabled: options.enabled ?? true,
  });
}

export function useDeleteMedia() {
  const queryClient = useQueryClient();
  return useApiMutation<MediaDeleteResponse, Error, MediaAssetId[]>({
    failurePolicy: { kind: "handled" },
    mutationFn: async (mediaAssetIds: MediaAssetId[]) => {
      const response = await deleteUserMediaApiMediaDeletionsPost({
        client: apiClient,
        body: { media_asset_ids: mediaAssetIds },
      });
      if (!response.data) {
        throw new ClientCodedError(CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE, undefined, {
          assetIdCount: mediaAssetIds.length,
        });
      }
      return response.data;
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.USER_MEDIA });
    },
  });
}

export function useDeletePendingMedia() {
  const queryClient = useQueryClient();
  return useApiMutation<MediaDeleteResponse, Error, MediaAssetId[]>({
    failurePolicy: { kind: "handled" },
    mutationFn: async (mediaAssetIds: MediaAssetId[]) => {
      const response = await deletePendingMediaApiMediaPendingDeletionsPost({
        client: apiClient,
        body: { media_asset_ids: mediaAssetIds },
      });
      if (!response.data) {
        throw new ClientCodedError(CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE, undefined, {
          assetIdCount: mediaAssetIds.length,
        });
      }
      return response.data;
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.USER_MEDIA });
    },
  });
}

export function useCleanupMedia() {
  const queryClient = useQueryClient();
  return useApiMutation<MediaCleanupResponse, Error, boolean>({
    failurePolicy: { kind: "handled" },
    mutationFn: async (deleteExpiredPending: boolean) => {
      const response = await cleanupUserMediaApiMediaCleanupPost({
        client: apiClient,
        body: { delete_expired_pending: deleteExpiredPending },
      });
      if (!response.data) {
        throw new ClientCodedError(CLIENT_ERROR_CODE.MEDIA_CLEANUP_EMPTY_RESPONSE, undefined, {
          deleteExpiredPending,
        });
      }
      return response.data;
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.USER_MEDIA });
    },
  });
}
