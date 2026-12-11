import type { TFunction } from "i18next";
import { getComposerAttachmentStatus } from "@/features/chat/hooks/composerAttachmentStatus";
import type { ComposerAttachment } from "@/features/chat/hooks/useComposerAttachments";
import type { UserSetting } from "@/hooks/userSettingState";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { type ByteSize, parseByteSize } from "@/types/semantic-types.gen";

export const getComposerMessageTextLimitStatus = (
  messageText: string,
  attachments: readonly ComposerAttachment[],
  limitBytes: ByteSize,
  attachmentLimitExceeded: boolean,
  messageTextLimitMessage: string,
): { exceedsLimit: boolean; validationMessage: string | undefined } => {
  const textParts = attachments.flatMap((attachment) => (attachment.kind === "text" ? [attachment.item.text] : []));
  const messageTextLimitExceeded = parseByteSize(new Blob([messageText, ...textParts]).size) > limitBytes;
  return {
    exceedsLimit: attachmentLimitExceeded || messageTextLimitExceeded,
    validationMessage: messageTextLimitExceeded ? messageTextLimitMessage : undefined,
  };
};

export const getComposerMessageStatus = (
  messageText: string,
  attachments: readonly ComposerAttachment[],
  setting: Pick<UserSetting, "message_text_max_bytes">,
  t: TFunction,
) => {
  const attachmentStatus = getComposerAttachmentStatus(attachments);
  const textLimitStatus = getComposerMessageTextLimitStatus(
    messageText,
    attachments,
    setting.message_text_max_bytes ?? USER_SETTING_DEFAULTS.message_text_max_bytes,
    attachmentStatus.exceedsLimit,
    t("chat.messageTextLimitExceeded"),
  );
  return { ...attachmentStatus, ...textLimitStatus };
};
