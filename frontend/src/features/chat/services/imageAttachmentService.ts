import { apiClient } from "@/lib/api-client";
import { EXT_FROM_MIME, MAX_PENDING_DELETE_KEYS, USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { deletePendingMediaApiMediaPendingDeletionsPost, uploadMediaApiMediaUploadsPost } from "@/types/api/sdk.gen";
import type { ClientImageResizePolicy } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import { type ClientImageResizeStrategy, resizeImageIfNeeded } from "../hooks/internal/imageResize";

const DEFAULT_CLIENT_IMAGE_RESIZE_STRATEGY: ClientImageResizeStrategy = {
  maxSidePx: USER_SETTING_DEFAULTS.client_image_resize_max_side_px,
  maxBytes: USER_SETTING_DEFAULTS.client_image_resize_max_bytes,
  avifQualityRatio: USER_SETTING_DEFAULTS.client_image_resize_avif_quality_ratio,
};

export class RequiredClientImageResizeError extends Error {
  constructor(cause: unknown) {
    super("Client image resize is required by policy but failed", { cause });
    this.name = "RequiredClientImageResizeError";
  }
}

export interface UploadedVisionImage {
  uploadId: MediaAssetId;
  pendingKey: MediaAssetId;
  expiresAt: string | null;
  blob: Blob;
  /** Real MIME type of `blob`, for preview rendering only. */
  mimeType: string;
  /** Canonical content type of the registered original variant; source of truth for ImagePart.media_type. */
  contentType: string;
}

const extensionForMime = (mimeType: string): string =>
  Object.entries(EXT_FROM_MIME).find(([candidate]) => candidate === mimeType)?.[1] ?? "bin";

export async function uploadVisionImage(
  source: Blob,
  mimeType: string,
  options: {
    client_image_resize_effective?: boolean;
    client_image_resize_policy?: ClientImageResizePolicy;
    client_image_resize_strategy?: ClientImageResizeStrategy;
    signal?: AbortSignal;
  } = {},
): Promise<UploadedVisionImage> {
  const autoResize = options.client_image_resize_effective ?? USER_SETTING_DEFAULTS.client_image_resize_effective;
  let blob = source;
  if (autoResize) {
    try {
      blob = await resizeImageIfNeeded(
        source as File,
        options.client_image_resize_strategy ?? DEFAULT_CLIENT_IMAGE_RESIZE_STRATEGY,
        options.signal,
      );
    } catch (error) {
      if (options.client_image_resize_policy === "required") {
        throw new RequiredClientImageResizeError(error);
      }
      blob = source;
    }
  }
  if (options.signal?.aborted) {
    throw new DOMException("Upload aborted", "AbortError");
  }
  const clientResized = blob !== source;
  const uploadMimeType = clientResized ? "image/avif" : mimeType;
  const originalName = source instanceof File ? source.name : `upload.${extensionForMime(mimeType)}`;
  const file = new File([blob], originalName, {
    type: uploadMimeType,
  });
  const response = await uploadMediaApiMediaUploadsPost({
    client: apiClient,
    body: {
      file,
      purpose: "vision",
      processing_source: clientResized ? "client_resized_by_canvas" : "raw",
    },
    signal: options.signal,
  });
  if (!response.data) {
    throw new Error("Upload failed: no response data");
  }
  return {
    uploadId: response.data.media_asset_id,
    pendingKey: response.data.media_asset_id,
    expiresAt: response.data.expires_at ?? null,
    blob,
    mimeType: uploadMimeType,
    contentType: response.data.content_type,
  };
}

/** Best-effort cleanup. Callers must never depend on deletion succeeding. */
export async function deletePendingMedia(mediaAssetIds: readonly MediaAssetId[]): Promise<void> {
  const uniqueMediaAssetIds = [...new Set(mediaAssetIds)];
  for (let offset = 0; offset < uniqueMediaAssetIds.length; offset += MAX_PENDING_DELETE_KEYS) {
    try {
      await deletePendingMediaApiMediaPendingDeletionsPost({
        client: apiClient,
        body: {
          media_asset_ids: uniqueMediaAssetIds.slice(offset, offset + MAX_PENDING_DELETE_KEYS),
        },
      });
    } catch {
      // Pending cleanup is deliberately best effort.
    }
  }
}
