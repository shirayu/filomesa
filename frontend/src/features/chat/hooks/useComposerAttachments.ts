import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { v7 as uuidv7 } from "uuid";
import { type AttachmentInputItem, resolveDropAvailability } from "@/features/chat/attachments/attachmentIngestion";
import { useAttachmentIngestionFeedback } from "@/features/chat/attachments/useAttachmentIngestionFeedback";
import { usePendingMediaCleanup } from "@/features/chat/hooks/usePendingMediaCleanup";
import { buildAudioPartRepresentations } from "@/features/chat/messages/audioRepresentations";
import { buildImagePartRepresentations } from "@/features/chat/messages/imageRepresentations";
import type { LocalImagePartWithRepresentations, LocalInputAudioPartWithRepresentations } from "@/types/chat";
import { type MediaAssetId, parsePartId } from "@/types/semantic-types.gen";
import { useComposerAttachmentMedia } from "./useComposerAttachmentMedia";
import {
  buildOrderedComposerPart,
  type ComposerAttachment,
  getComposerAttachmentAdmissionState,
  getComposerAttachmentLimitState,
  textAttachmentLimits as getTextAttachmentLimits,
  ingestComposerAttachmentItem,
  reorderComposerAttachments,
  type UseComposerAttachmentsOptions,
  type UseComposerAttachmentsReturn,
} from "./useComposerAttachments.types";
import { useComposerAttachmentText } from "./useComposerAttachmentText";
import { useComposerAttachmentUploads } from "./useComposerAttachmentUploads";

export type { ComposerAttachment } from "./useComposerAttachments.types";
export {
  canAddExistingMedia,
  getComposerAttachmentAdmissionState,
  getComposerAttachmentLimitState,
  reorderComposerAttachments,
} from "./useComposerAttachments.types";

type ImageEntry = Extract<ComposerAttachment, { kind: "image" }>;
type AudioEntry = Extract<ComposerAttachment, { kind: "audio" }>;
const imageEntries = (attachments: readonly ComposerAttachment[]): ImageEntry[] =>
  attachments.filter((attachment): attachment is ImageEntry => attachment.kind === "image");
const audioEntries = (attachments: readonly ComposerAttachment[]): AudioEntry[] =>
  attachments.filter((attachment): attachment is AudioEntry => attachment.kind === "audio");

export function useComposerAttachments({
  clientImageResizeEffective,
  clientImageResizePolicy,
  clientImageResizeStrategy,
  messageTextMaxBytes,
  messageText,
  attachDisabled,
  imageAttachDisabled,
  audioAttachDisabled,
}: UseComposerAttachmentsOptions): UseComposerAttachmentsReturn {
  const [attachments, setAttachments] = useState<ComposerAttachment[]>([]);
  const attachmentsRef = useRef<ComposerAttachment[]>([]);
  const { reportIngestion } = useAttachmentIngestionFeedback();
  const { deletePendingKeys, flushPendingDeleteKeys } = usePendingMediaCleanup();

  const updateAttachments = useCallback((update: (current: ComposerAttachment[]) => ComposerAttachment[]) => {
    const next = update(attachmentsRef.current);
    attachmentsRef.current = next;
    setAttachments(next);
  }, []);

  const textLimits = useMemo(() => getTextAttachmentLimits(messageTextMaxBytes), [messageTextMaxBytes]);
  const uploads = useComposerAttachmentUploads({
    attachmentsRef,
    updateAttachments,
    deletePendingKeys,
    clientImageResizeEffective,
    clientImageResizePolicy,
    clientImageResizeStrategy,
  });
  const text = useComposerAttachmentText({ attachmentsRef, attachments, updateAttachments, textLimits, messageText });
  const media = useComposerAttachmentMedia({
    attachmentsRef,
    updateAttachments,
    imageAttachDisabled,
    audioAttachDisabled,
  });
  const { ingestImages, ingestAudios, removeImage, removeAudio, retryImageUpload, retryAudioUpload, disposeUploads } =
    uploads;

  const attachedImages = useMemo(() => imageEntries(attachments).map((entry) => entry.item), [attachments]);
  const attachedAudios = useMemo(() => audioEntries(attachments).map((entry) => entry.item), [attachments]);
  const isUploading =
    attachedImages.some((image) => image.state === "uploading") ||
    attachedAudios.some((audio) => audio.state === "uploading");
  const { imageCount } = getComposerAttachmentAdmissionState(attachments);
  const { isAtImageLimit } = getComposerAttachmentLimitState({ imageCount });

  const buildImageParts = useCallback(
    (): LocalImagePartWithRepresentations[] =>
      attachedImages
        .filter((image) => image.pendingKey !== null && image.state === "uploaded")
        .map((image) => ({
          id: parsePartId(uuidv7()),
          type: "image",
          media_type: image.contentType!,
          media_asset_id: image.pendingKey!,
          filename: image.name,
          quality_hint: "auto",
          original_size_bytes: image.originalSizeBytes,
          ...buildImagePartRepresentations(image.pendingKey!),
        })),
    [attachedImages],
  );
  const buildAudioParts = useCallback(
    (): LocalInputAudioPartWithRepresentations[] =>
      attachedAudios
        .filter((audio) => audio.pendingKey !== null && audio.state === "uploaded")
        .map((audio) => ({
          id: parsePartId(uuidv7()),
          type: "input_audio",
          media_type: audio.mimeType,
          media_asset_id: audio.pendingKey!,
          format: audio.format,
          filename: audio.name,
          original_size_bytes: audio.originalSizeBytes,
          ...buildAudioPartRepresentations(audio.pendingKey!),
        })),
    [attachedAudios],
  );
  const prepareSend = useCallback(
    (content: string) => {
      const imageByAsset = new Map(buildImageParts().map((part) => [part.media_asset_id, part]));
      const audioByAsset = new Map(buildAudioParts().map((part) => [part.media_asset_id, part]));
      return {
        content: content.trim(),
        attachmentParts: attachments.flatMap((attachment) =>
          buildOrderedComposerPart(attachment, imageByAsset, audioByAsset, text.textParts, text.attachedTextFiles),
        ),
      };
    },
    [attachments, buildAudioParts, buildImageParts, text.attachedTextFiles, text.textParts],
  );

  const handleItems = useCallback(
    (items: readonly AttachmentInputItem[]) => {
      if (attachDisabled) return;
      void (async () => {
        for (const item of items) {
          reportIngestion(
            await ingestComposerAttachmentItem(item, {
              ingestImages,
              ingestAudios,
              ingestTextFiles: text.ingestTextFiles,
              imageAttachDisabled,
              audioAttachDisabled,
            }),
          );
        }
      })();
    },
    [
      attachDisabled,
      audioAttachDisabled,
      imageAttachDisabled,
      reportIngestion,
      text.ingestTextFiles,
      ingestAudios,
      ingestImages,
    ],
  );
  const attachText = text.attachText;
  const attachPastedText = useCallback(
    (value: string) => reportIngestion(attachText(value)),
    [reportIngestion, attachText],
  );
  const getPendingKeys = useCallback(
    (): MediaAssetId[] =>
      attachments.flatMap((entry) =>
        (entry.kind === "image" || entry.kind === "audio") && entry.item.pendingKey ? [entry.item.pendingKey] : [],
      ),
    [attachments],
  );
  const clearAll = useCallback(() => {
    disposeUploads();
    updateAttachments(() => []);
  }, [disposeUploads, updateAttachments]);
  const discardAll = useCallback(() => {
    const keys = getPendingKeys();
    if (keys.length > 0) void deletePendingKeys(keys);
    clearAll();
  }, [clearAll, deletePendingKeys, getPendingKeys]);

  useEffect(() => () => disposeUploads(), [disposeUploads]);

  const dropAvailability = useMemo(
    () =>
      resolveDropAvailability([
        { unavailable: attachDisabled, reason: "model_unsupported" },
        { unavailable: isUploading, reason: "upload_in_progress" },
      ]),
    [attachDisabled, isUploading],
  );

  return {
    orderedAttachments: attachments,
    reorderAttachments: (fromIndex, toIndex) =>
      updateAttachments((previous) => reorderComposerAttachments(previous, fromIndex, toIndex)),
    ...media,
    removeImage,
    removeAudio,
    retryImageUpload,
    retryAudioUpload,
    removeTextFile: text.removeTextFile,
    restoreTextFile: text.restoreTextFile,
    editTextFile: text.editTextFile,
    prepareSend,
    clearAll,
    discardAll,
    handleItems,
    attachPastedText,
    dropAvailability,
    isAtImageLimit,
    getPendingKeys,
    flushPendingDeleteKeys,
  };
}
