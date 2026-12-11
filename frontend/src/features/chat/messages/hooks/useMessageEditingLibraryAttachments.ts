import { type Dispatch, type SetStateAction, useCallback, useState } from "react";
import type { MediaSelectionReason } from "@/features/chat/attachments/mediaSelection";
import {
  getExistingMediaAdmissionReason,
  isSelectableMediaItem,
  mediaItemToAttachment,
  mediaItemToPart,
} from "@/features/chat/attachments/mediaSelection";
import {
  appendEditAttachmentOrder,
  type EditAttachmentOrderEntry,
  type EditLibraryAttachment,
  libraryEditAttachmentKey,
  removeEditAttachmentOrderKey,
} from "@/features/chat/messages/editing";
import type { MediaResponseItem } from "@/types/api/types.gen";
import type { ClientAttachmentId } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";
import type { EditAttachmentState } from "./useMessageEditAttachments.types";
import type { EditAudioAttachmentState } from "./useMessageEditAudioAttachments.types";

export function useMessageEditingLibraryAttachments({
  imageState,
  audioState,
  setAttachmentOrder,
  imageAttachDisabled,
  audioAttachDisabled,
}: {
  imageState: EditAttachmentState;
  audioState: EditAudioAttachmentState;
  setAttachmentOrder: Dispatch<SetStateAction<EditAttachmentOrderEntry[]>>;
  imageAttachDisabled: boolean;
  audioAttachDisabled: boolean;
}): {
  libraryAttachments: EditLibraryAttachment[];
  addLibraryAttachment: (item: MediaResponseItem) => boolean;
  getLibraryAttachmentDisabledReason: (item: MediaResponseItem) => MediaSelectionReason | null;
  removeLibraryAttachment: (clientId: ClientAttachmentId) => void;
  clearLibraryAttachments: () => void;
} {
  const [libraryAttachments, setLibraryAttachments] = useState<EditLibraryAttachment[]>([]);
  const getLibraryAttachmentDisabledReason = useCallback(
    (item: MediaResponseItem): MediaSelectionReason | null => {
      const attachment = mediaItemToAttachment(item);
      if (!attachment) return null;
      const imageLibrary = libraryAttachments.filter((candidate) => candidate.kind === "image");
      const audioLibrary = libraryAttachments.filter((candidate) => candidate.kind === "audio");
      return getExistingMediaAdmissionReason({
        attachment,
        imageCount: imageState.retainedImageParts.length + imageState.pendingImages.length + imageLibrary.length,
        audioCount: audioState.retainedAudioParts.length + audioState.pendingAudios.length + audioLibrary.length,
        imageBytes: sumByteSizes([
          imageState.knownTotalBytes,
          ...imageLibrary.map((candidate) => candidate.originalSizeBytes),
        ]),
        assetIds: new Set([
          ...imageState.retainedImageParts.map((part) => part.media_asset_id),
          ...audioState.retainedAudioParts.map((part) => part.media_asset_id),
          ...imageState.pendingImages.flatMap((pending) => (pending.pendingKey ? [pending.pendingKey] : [])),
          ...audioState.pendingAudios.flatMap((pending) => (pending.pendingKey ? [pending.pendingKey] : [])),
          ...libraryAttachments.map((candidate) => candidate.assetId),
        ]),
        imageAttachDisabled,
        audioAttachDisabled,
      });
    },
    [audioAttachDisabled, audioState, imageAttachDisabled, imageState, libraryAttachments],
  );
  const addLibraryAttachment = useCallback(
    (item: MediaResponseItem): boolean => {
      if (!isSelectableMediaItem(item)) return false;
      const attachment = mediaItemToAttachment(item);
      if (!attachment) return false;
      if (getLibraryAttachmentDisabledReason(item) !== null) return false;
      setLibraryAttachments((current) => [...current, { ...attachment, part: mediaItemToPart(attachment) }]);
      setAttachmentOrder((current) =>
        appendEditAttachmentOrder(current, [
          { key: libraryEditAttachmentKey(attachment.kind, attachment.clientId), kind: attachment.kind },
        ]),
      );
      return true;
    },
    [getLibraryAttachmentDisabledReason, setAttachmentOrder],
  );
  const removeLibraryAttachment = useCallback(
    (clientId: ClientAttachmentId) => {
      const target = libraryAttachments.find((attachment) => attachment.clientId === clientId);
      if (!target) return;
      setLibraryAttachments((current) => current.filter((attachment) => attachment.clientId !== clientId));
      setAttachmentOrder((current) =>
        removeEditAttachmentOrderKey(current, libraryEditAttachmentKey(target.kind, clientId)),
      );
    },
    [libraryAttachments, setAttachmentOrder],
  );
  const clearLibraryAttachments = useCallback(() => setLibraryAttachments([]), []);
  return {
    libraryAttachments,
    addLibraryAttachment,
    getLibraryAttachmentDisabledReason,
    removeLibraryAttachment,
    clearLibraryAttachments,
  };
}
