import { apiClient } from "@/lib/api-client";
import { AUDIO_PROVIDER_FORMAT_BY_MIME, EXT_FROM_MIME } from "@/types/api/contracts.gen";
import { uploadMediaApiMediaUploadsPost } from "@/types/api/sdk.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";

export interface UploadedAudio {
  uploadId: MediaAssetId;
  pendingKey: MediaAssetId;
  expiresAt: string | null;
  blob: Blob;
  mimeType: string;
  format: string;
}

const extensionForMime = (mimeType: string): string =>
  Object.entries(EXT_FROM_MIME).find(([candidate]) => candidate === mimeType)?.[1] ?? "bin";

const providerFormatForMime = (mimeType: string): string | null =>
  Object.entries(AUDIO_PROVIDER_FORMAT_BY_MIME).find(([candidate]) => candidate === mimeType)?.[1] ?? null;

export async function uploadAudio(
  source: Blob,
  mimeType: string,
  options: { signal?: AbortSignal } = {},
): Promise<UploadedAudio> {
  const format = providerFormatForMime(mimeType);
  if (!format) {
    throw new Error(`Unsupported audio MIME type: ${mimeType}`);
  }
  if (options.signal?.aborted) {
    throw new DOMException("Upload aborted", "AbortError");
  }

  const originalName = source instanceof File ? source.name : `upload.${extensionForMime(mimeType)}`;
  const file = new File([source], originalName, { type: mimeType });
  const response = await uploadMediaApiMediaUploadsPost({
    client: apiClient,
    body: {
      file,
      purpose: "audio",
      processing_source: "raw",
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
    blob: source,
    mimeType,
    format,
  };
}
