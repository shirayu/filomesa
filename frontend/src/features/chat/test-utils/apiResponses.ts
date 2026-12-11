import { buildByteSize } from "@/test/utils/semantic-type-builders";
import type { uploadMediaApiMediaUploadsPost } from "@/types/api/sdk.gen";
import type { MediaUploadResponse } from "@/types/api/types.gen";

export type MockMediaUploadResult = Awaited<ReturnType<typeof uploadMediaApiMediaUploadsPost>>;
export type MockMediaUploadSuccess = {
  data: MediaUploadResponse;
  error: undefined;
  request?: Request;
  response?: Response;
};

export const createMockMediaUploadResult = (
  mediaAssetId: MediaUploadResponse["media_asset_id"],
  overrides: Partial<MediaUploadResponse> = {},
): MockMediaUploadSuccess => ({
  data: {
    media_asset_id: mediaAssetId,
    expires_at: "2030-01-01T00:00:00.000Z",
    // Every vision upload is transformed server-side to canonical AVIF (see image_transformer.py),
    // regardless of client resize / processing_source. Tests that need to assert a request MIME
    // was preserved should assert against the request payload, not this response content_type.
    content_type: "image/avif",
    source_size_bytes: buildByteSize(1024),
    original_variant_size_bytes: buildByteSize(1024),
    processing_source: "raw",
    ...overrides,
  },
  error: undefined,
});
