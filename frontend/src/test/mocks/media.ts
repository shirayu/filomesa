import {
  buildByteSize,
  buildErrorId,
  buildMediaAssetId,
  buildMessageId,
  buildSessionId,
} from "@/test/utils/semantic-type-builders";
import type {
  ErrorResponse,
  MediaListResponse,
  MediaListSummary,
  MediaReferenceResponseItem,
  MediaResponseItem,
  MediaVariantResponseItem,
} from "@/types/api/types.gen";

export type ApiSuccess<T> = {
  data: T;
  error: undefined;
  response: Response;
  request: Request;
};

export type ApiFailure = {
  data: undefined;
  error: ErrorResponse;
  response: Response;
  request: Request;
};

export const createApiSuccess = <T>(data: T): ApiSuccess<T> => ({
  data,
  error: undefined,
  response: new Response(),
  request: new Request("http://test"),
});

export const createApiFailure = (detail = "API error"): ApiFailure => ({
  data: undefined,
  error: {
    detail,
    error_id: buildErrorId(),
    error_code: "error.media.storageError",
    category: "media",
    workflow_error_policy: null,
  },
  response: new Response(null, { status: 500 }),
  request: new Request("http://test"),
});

export const createMockMediaVariant = (
  overrides: Partial<MediaVariantResponseItem> = {},
): MediaVariantResponseItem => ({
  kind: "thumbnail",
  content_type: "image/jpeg",
  size_bytes: buildByteSize(1024),
  image_properties: null,
  audio_properties: null,
  ...overrides,
});

export const createMockMediaItem = (overrides: Partial<MediaResponseItem> = {}): MediaResponseItem => ({
  media_asset_id: buildMediaAssetId("media-asset-1"),
  status: "unreferenced",
  state: "persistent",
  purpose: "vision",
  display_name: "test-image.png",
  original_filename: "test-image.png",
  source_size_bytes: buildByteSize(2048),
  stored_size_bytes: buildByteSize(1024),
  original_variant_size_bytes: buildByteSize(1024),
  created_at: "2026-01-01T12:00:00Z",
  content_type: "image/png",
  expires_at: null,
  preview_url: "/preview-1",
  download_url: "/download-1",
  referenced_session_count: 0,
  image_properties: { width: 200, height: 150 },
  audio_properties: null,
  variants: [],
  ...overrides,
});

export const createMockMediaSummary = (overrides: Partial<MediaListSummary> = {}): MediaListSummary => ({
  total_source_size_bytes: buildByteSize(2048),
  total_original_variant_size_bytes: buildByteSize(1024),
  total_stored_size_bytes: buildByteSize(1024),
  total_variants_count: 0,
  temporary_count: 0,
  in_use_count: 0,
  unreferenced_count: 1,
  vision_count: 1,
  audio_count: 0,
  document_count: 0,
  ...overrides,
});

export const createMockMediaListResponse = ({
  items = [createMockMediaItem()],
  summary,
  next_cursor = null,
}: {
  items?: MediaResponseItem[];
  summary?: Partial<MediaListSummary>;
  next_cursor?: string | null;
} = {}): MediaListResponse => ({
  items,
  summary: createMockMediaSummary(summary),
  next_cursor,
});

export const createMockMediaReference = (
  overrides: Partial<MediaReferenceResponseItem> = {},
): MediaReferenceResponseItem => ({
  session_id: buildSessionId("session-1"),
  session_title: "Test session",
  message_id: buildMessageId("message-1"),
  message_role: "user",
  created_at: "2026-01-01T12:00:00Z",
  ...overrides,
});
