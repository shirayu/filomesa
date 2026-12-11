import type { ComposerAttachment } from "@/features/chat/hooks/useComposerAttachments.types";
import { CONTENT_PART_TYPE, type ContentPartType, TEMPORARY_EXPIRE_PART_TYPES } from "@/types/api/contracts.gen";

const temporaryExpirePartTypes = new Set<ContentPartType>(TEMPORARY_EXPIRE_PART_TYPES);

export const hasTemporaryExpiringAttachments = (attachments: readonly ComposerAttachment[]): boolean =>
  attachments.some((attachment) => {
    if (attachment.kind === "image" || attachment.kind === "audio") {
      return temporaryExpirePartTypes.has(CONTENT_PART_TYPE.IMAGE);
    }
    if (attachment.kind === "text") {
      return temporaryExpirePartTypes.has(CONTENT_PART_TYPE.TEXT_ATTACHMENT);
    }
    return false;
  });
