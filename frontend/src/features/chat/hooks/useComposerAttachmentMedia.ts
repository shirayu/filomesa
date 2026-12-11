import { useCallback } from "react";
import { isSelectableMediaItem, mediaItemToAttachment } from "@/features/chat/attachments/mediaSelection";
import type { MediaResponseItem } from "@/types/api/types.gen";
import type { ClientAttachmentId } from "@/types/local-ids";
import { type ComposerAttachment, canAddExistingMedia } from "./useComposerAttachments.types";

type AttachmentStateRef = { current: ComposerAttachment[] };
type UpdateAttachments = (update: (current: ComposerAttachment[]) => ComposerAttachment[]) => void;

export interface UseComposerAttachmentMediaOptions {
  attachmentsRef: AttachmentStateRef;
  updateAttachments: UpdateAttachments;
  imageAttachDisabled: boolean;
  audioAttachDisabled: boolean;
}

export function useComposerAttachmentMedia({
  attachmentsRef,
  updateAttachments,
  imageAttachDisabled,
  audioAttachDisabled,
}: UseComposerAttachmentMediaOptions) {
  const addExistingMedia = useCallback(
    (item: MediaResponseItem): boolean => {
      const attachment = mediaItemToAttachment(item);
      if (!attachment || !isSelectableMediaItem(item)) return false;
      const current = attachmentsRef.current;
      if (
        !canAddExistingMedia({
          attachment,
          imageAttachDisabled,
          audioAttachDisabled,
          attachments: current,
        })
      )
        return false;
      updateAttachments((previous) => [
        ...previous,
        { kind: "existing", clientId: attachment.clientId, item: attachment },
      ]);
      return true;
    },
    [attachmentsRef, audioAttachDisabled, imageAttachDisabled, updateAttachments],
  );

  const removeExistingMedia = useCallback(
    (clientId: ClientAttachmentId) =>
      updateAttachments((previous) => previous.filter((entry) => entry.clientId !== clientId)),
    [updateAttachments],
  );

  return { addExistingMedia, removeExistingMedia };
}
