import { v7 as uuidv7 } from "uuid";
import type { NormalizedAttachmentUploadError } from "@/features/chat/attachments/uploadError";
import { buildAudioPartRepresentations } from "@/features/chat/messages/audioRepresentations";
import type { EditPendingAudio } from "@/features/chat/messages/editing";
import type { UploadedAudio } from "@/features/chat/services/audioAttachmentService";
import { AUDIO_MAX_PER_MESSAGE } from "@/types/api/contracts.gen";
import type { LocalInputAudioPartWithRepresentations, RenderableInputAudioPart } from "@/types/chat";
import { createClientAttachmentId } from "@/types/local-ids";
import type { ByteSize, MediaAssetId } from "@/types/semantic-types.gen";
import { parseByteSize, parsePartId } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";

export const getPendingKeys = (audios: readonly EditPendingAudio[]): MediaAssetId[] =>
  audios.flatMap((audio) => (audio.pendingKey ? [audio.pendingKey] : []));

export const revokePendingPreviews = (audios: readonly EditPendingAudio[]) => {
  for (const audio of audios) URL.revokeObjectURL(audio.previewUrl);
};

export const getKnownOriginalBytes = (
  retained: readonly RenderableInputAudioPart[],
  pending: readonly EditPendingAudio[],
): ByteSize =>
  sumByteSizes([
    // Assets with an unknown original size are excluded from the sum instead of being counted as 0 bytes.
    ...retained.flatMap((audio) => (audio.original_size_bytes == null ? [] : [audio.original_size_bytes])),
    ...pending.map((audio) => audio.originalSizeBytes),
  ]);

export const canSaveEditAudioAttachments = (
  retainedCount: number,
  pending: readonly EditPendingAudio[],
  exceedsLimit: boolean,
  isUploading: boolean,
): boolean =>
  retainedCount + pending.length <= AUDIO_MAX_PER_MESSAGE &&
  !exceedsLimit &&
  !isUploading &&
  pending.every((audio) => audio.state !== "failed");

export const createPendingEditAudio = (file: File, mimeType: string, format: string): EditPendingAudio => ({
  clientId: createClientAttachmentId(),
  name: file.name,
  previewUrl: URL.createObjectURL(file),
  blob: file,
  originalSizeBytes: parseByteSize(file.size),
  mimeType,
  format,
  pendingKey: null,
  uploadId: null,
  expiresAt: null,
  state: "uploading",
  error: null,
  errorCode: null,
  failureKind: null,
  retryable: false,
});

export const markEditAudioUploading = (audio: EditPendingAudio): EditPendingAudio => ({
  ...audio,
  state: "uploading",
  error: null,
  errorCode: null,
  failureKind: null,
  retryable: false,
});

export const markEditAudioUploaded = (audio: EditPendingAudio, uploaded: UploadedAudio): EditPendingAudio => ({
  ...audio,
  blob: uploaded.blob,
  mimeType: uploaded.mimeType,
  format: uploaded.format,
  pendingKey: uploaded.pendingKey,
  uploadId: uploaded.uploadId,
  expiresAt: uploaded.expiresAt,
  state: "uploaded",
  error: null,
  errorCode: null,
  failureKind: null,
  retryable: false,
});

export const markEditAudioFailed = (
  audio: EditPendingAudio,
  normalized: NormalizedAttachmentUploadError,
): EditPendingAudio => ({
  ...audio,
  state: "failed",
  error: normalized.message,
  errorCode: normalized.errorCode,
  failureKind: normalized.failureKind,
  retryable: normalized.retryable,
});

export const markEditAudioNeedsReupload = (audio: EditPendingAudio): EditPendingAudio => ({
  ...audio,
  pendingKey: null,
  uploadId: null,
  expiresAt: null,
  state: "needs_reupload",
  error: null,
  errorCode: null,
  failureKind: null,
  retryable: true,
});

export const pendingEditAudioToPart = (audio: EditPendingAudio): LocalInputAudioPartWithRepresentations => ({
  id: parsePartId(uuidv7()),
  type: "input_audio",
  media_type: audio.mimeType,
  media_asset_id: audio.pendingKey!,
  format: audio.format,
  filename: audio.name,
  original_size_bytes: audio.originalSizeBytes,
  ...buildAudioPartRepresentations(audio.pendingKey!),
});
