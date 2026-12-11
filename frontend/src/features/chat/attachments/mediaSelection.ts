import { v7 as uuidv7 } from "uuid";
import { buildAudioPartRepresentations } from "@/features/chat/messages/audioRepresentations";
import { buildImagePartRepresentations } from "@/features/chat/messages/imageRepresentations";
import {
  AUDIO_MAX_BYTES,
  AUDIO_MAX_PER_MESSAGE,
  AUDIO_PROVIDER_FORMAT_BY_MIME,
  IMAGE_MAX_PER_MESSAGE,
  IMAGE_MIME_TYPE,
  IMAGE_TOTAL_MAX_BYTES,
} from "@/types/api/contracts.gen";
import type { MediaResponseItem } from "@/types/api/types.gen";
import type { LocalImagePartWithRepresentations, LocalInputAudioPartWithRepresentations } from "@/types/chat";
import { type ClientAttachmentId, trustedClientAttachmentId } from "@/types/local-ids";
import { type ByteSize, type MediaAssetId, parsePartId } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";

export type ExistingMediaKind = "image" | "audio";

export const MEDIA_SELECTION_REASON = {
  ALREADY_ATTACHED: "already_attached",
  NOT_PERSISTENT: "not_persistent",
  MISSING_CONTENT_TYPE: "missing_content_type",
  UNSUPPORTED_PURPOSE: "unsupported_purpose",
  UNSUPPORTED_MIME: "unsupported_mime",
  MODEL_UNSUPPORTED: "model_unsupported",
  MAX_COUNT: "max_count",
  SIZE_LIMIT: "size_limit",
} as const;

export type MediaSelectionReason = (typeof MEDIA_SELECTION_REASON)[keyof typeof MEDIA_SELECTION_REASON];

type StaticMediaSelectionReason =
  | typeof MEDIA_SELECTION_REASON.NOT_PERSISTENT
  | typeof MEDIA_SELECTION_REASON.MISSING_CONTENT_TYPE
  | typeof MEDIA_SELECTION_REASON.UNSUPPORTED_PURPOSE
  | typeof MEDIA_SELECTION_REASON.UNSUPPORTED_MIME;

type ExistingMediaAttachmentBase = {
  clientId: ClientAttachmentId;
  assetId: MediaAssetId;
  name: string;
  filename: string | null;
  contentType: string;
  originalSizeBytes: ByteSize;
  previewUrl: string | null;
  downloadUrl: string;
};

export type ExistingMediaAttachment =
  | (ExistingMediaAttachmentBase & { kind: "image" })
  | (ExistingMediaAttachmentBase & { kind: "audio"; format: string });

const IMAGE_MIME_VALUES = new Set<string>(Object.values(IMAGE_MIME_TYPE));

const sizeForMediaItem = (item: MediaResponseItem): ByteSize =>
  item.source_size_bytes ?? item.original_variant_size_bytes;

export const classifyMediaItem = (item: MediaResponseItem): StaticMediaSelectionReason | null => {
  if (item.state !== "persistent") return MEDIA_SELECTION_REASON.NOT_PERSISTENT;
  if (item.content_type === null) return MEDIA_SELECTION_REASON.MISSING_CONTENT_TYPE;
  if (item.purpose !== "vision" && item.purpose !== "audio") return MEDIA_SELECTION_REASON.UNSUPPORTED_PURPOSE;
  if (item.purpose === "vision" && !IMAGE_MIME_VALUES.has(item.content_type)) {
    return MEDIA_SELECTION_REASON.UNSUPPORTED_MIME;
  }
  if (item.purpose === "audio" && !(item.content_type in AUDIO_PROVIDER_FORMAT_BY_MIME)) {
    return MEDIA_SELECTION_REASON.UNSUPPORTED_MIME;
  }
  return null;
};

export const isSelectableMediaItem = (item: MediaResponseItem): boolean => classifyMediaItem(item) === null;

export type ExistingMediaAdmissionContext = {
  imageCount: number;
  audioCount: number;
  imageBytes: ByteSize;
  assetIds: ReadonlySet<MediaAssetId>;
  imageAttachDisabled: boolean;
  audioAttachDisabled: boolean;
};

export const getExistingMediaAdmissionReason = ({
  attachment,
  imageCount,
  audioCount,
  imageBytes,
  assetIds,
  imageAttachDisabled,
  audioAttachDisabled,
}: ExistingMediaAdmissionContext & { attachment: ExistingMediaAttachment }): MediaSelectionReason | null => {
  if (assetIds.has(attachment.assetId)) return MEDIA_SELECTION_REASON.ALREADY_ATTACHED;
  if (attachment.kind === "image") {
    if (imageAttachDisabled) return MEDIA_SELECTION_REASON.MODEL_UNSUPPORTED;
    if (imageCount >= IMAGE_MAX_PER_MESSAGE) return MEDIA_SELECTION_REASON.MAX_COUNT;
    if (sumByteSizes([imageBytes, attachment.originalSizeBytes]) > IMAGE_TOTAL_MAX_BYTES) {
      return MEDIA_SELECTION_REASON.SIZE_LIMIT;
    }
    return null;
  }
  if (audioAttachDisabled) return MEDIA_SELECTION_REASON.MODEL_UNSUPPORTED;
  if (audioCount >= AUDIO_MAX_PER_MESSAGE) return MEDIA_SELECTION_REASON.MAX_COUNT;
  if (attachment.originalSizeBytes > AUDIO_MAX_BYTES) return MEDIA_SELECTION_REASON.SIZE_LIMIT;
  return null;
};

export const mediaItemToAttachment = (item: MediaResponseItem): ExistingMediaAttachment | null => {
  if (!isSelectableMediaItem(item) || item.content_type === null) return null;
  const base = {
    clientId: trustedClientAttachmentId(uuidv7()),
    assetId: item.media_asset_id,
    name: item.display_name,
    filename: item.original_filename ?? null,
    contentType: item.content_type,
    originalSizeBytes: sizeForMediaItem(item),
    previewUrl: item.preview_url,
    downloadUrl: item.download_url,
  };
  if (item.purpose === "vision") return { ...base, kind: "image" };
  const format = Object.entries(AUDIO_PROVIDER_FORMAT_BY_MIME).find(([mime]) => mime === item.content_type)?.[1];
  return format ? { ...base, kind: "audio", format } : null;
};

export const mediaItemToPart = (
  attachment: ExistingMediaAttachment,
): LocalImagePartWithRepresentations | LocalInputAudioPartWithRepresentations => {
  if (attachment.kind === "image") {
    return {
      id: parsePartId(uuidv7()),
      type: "image",
      media_type: attachment.contentType,
      media_asset_id: attachment.assetId,
      filename: attachment.filename,
      quality_hint: "auto",
      original_size_bytes: attachment.originalSizeBytes,
      ...buildImagePartRepresentations(attachment.assetId),
    };
  }
  return {
    id: parsePartId(uuidv7()),
    type: "input_audio",
    media_type: attachment.contentType,
    media_asset_id: attachment.assetId,
    format: attachment.format,
    filename: attachment.filename,
    original_size_bytes: attachment.originalSizeBytes,
    ...buildAudioPartRepresentations(attachment.assetId),
  };
};
