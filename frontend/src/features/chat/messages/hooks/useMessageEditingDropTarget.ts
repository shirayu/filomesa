import { useMemo } from "react";
import type { AttachmentIngestionResult, AttachmentInputItem } from "@/features/chat/attachments/attachmentIngestion";
import { resolveDropAvailability } from "@/features/chat/attachments/attachmentIngestion";
import type { ImageDropTargetDisplay } from "@/features/chat/attachments/ImageDropProvider";
import { useImageDropTarget } from "@/features/chat/attachments/ImageDropProvider";
import { AUDIO_MAX_PER_MESSAGE, IMAGE_MAX_PER_MESSAGE } from "@/types/api/contracts.gen";
import type { EditAttachmentActions } from "./useMessageEditAttachments.types";
import type { EditAudioAttachmentActions } from "./useMessageEditAudioAttachments.types";
import { ingestEditItemsInOrder } from "./useMessageEditingIngestion";
import type { EditTextAttachmentActions } from "./useMessageEditTextAttachments.types";

export function useMessageEditingDropTarget({
  editing,
  isSaving,
  isImageUploading,
  imageCount,
  isAudioUploading,
  audioCount,
  imageActions,
  audioActions,
  textActions,
  reportIngestion,
}: {
  editing: boolean;
  isSaving: boolean;
  isImageUploading: boolean;
  imageCount: number;
  isAudioUploading: boolean;
  audioCount: number;
  imageActions: Pick<EditAttachmentActions, "ingest">;
  audioActions: Pick<EditAudioAttachmentActions, "ingest">;
  textActions: Pick<EditTextAttachmentActions, "ingest">;
  reportIngestion: (result: AttachmentIngestionResult) => void;
}): ImageDropTargetDisplay {
  const target = useMemo(
    () =>
      editing
        ? {
            kind: "message-edit" as const,
            priority: 100,
            availability: resolveDropAvailability([
              { unavailable: isSaving, reason: "saving" },
              { unavailable: isImageUploading || isAudioUploading, reason: "upload_in_progress" },
              {
                unavailable: imageCount >= IMAGE_MAX_PER_MESSAGE && audioCount >= AUDIO_MAX_PER_MESSAGE,
                reason: "max_count",
              },
            ]),
            onItems: (items: readonly AttachmentInputItem[]) => {
              void ingestEditItemsInOrder(
                items,
                imageActions.ingest,
                audioActions.ingest,
                textActions.ingest,
                reportIngestion,
              );
            },
          }
        : null,
    [
      audioActions.ingest,
      audioCount,
      editing,
      imageActions.ingest,
      imageCount,
      isAudioUploading,
      isImageUploading,
      isSaving,
      reportIngestion,
      textActions.ingest,
    ],
  );
  return useImageDropTarget(target);
}
