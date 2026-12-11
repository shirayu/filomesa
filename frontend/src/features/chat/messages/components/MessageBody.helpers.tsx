import {
  type AttachmentIngestionResult,
  filesToAttachmentItems,
  splitAttachmentItemsByKind,
} from "@/features/chat/attachments/attachmentIngestion";
import type { EditAttachmentActions } from "@/features/chat/messages/hooks/useMessageEditAttachments.types";
import type { EditAudioAttachmentActions } from "@/features/chat/messages/hooks/useMessageEditAudioAttachments.types";
import type { EditTextAttachmentActions } from "@/features/chat/messages/hooks/useMessageEditTextAttachments.types";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";
import { MessageOrderedAttachmentParts, type OrderedMessageAttachmentPart } from "./MessageAttachmentSections";

export const ingestDroppedEditFiles = async (
  files: FileList,
  editAttachmentActions: EditAttachmentActions,
  editAudioAttachmentActions: EditAudioAttachmentActions,
  editTextAttachmentActions: EditTextAttachmentActions,
  reportIngestion: (result: AttachmentIngestionResult) => void,
) => {
  for (const item of filesToAttachmentItems(files)) {
    const { imageItems, audioItems, textItems, unsupported } = await splitAttachmentItemsByKind([item]);
    if (imageItems.length > 0) await editAttachmentActions.ingest(imageItems);
    if (audioItems.length > 0) await editAudioAttachmentActions.ingest(audioItems);
    if (textItems.length > 0) await editTextAttachmentActions.ingest(textItems);
    if (unsupported.length > 0) reportIngestion({ accepted: [], rejected: unsupported });
  }
};

export const isImagePart = (part: Message["parts"][number]): part is RenderableImagePart => part.type === "image";
export const isTextAttachmentPart = (part: Message["parts"][number]): part is TextAttachmentPart =>
  part.type === "text_attachment";
export const isInputAudioPart = (part: Message["parts"][number]): part is RenderableInputAudioPart =>
  part.type === "input_audio";

export const MessageAttachmentDisplaySections = ({
  isEditing,
  message,
  attachmentParts,
  labelImages,
  labelAudio,
  labelTextAttachments,
  onEditTextAttachment,
}: {
  isEditing: boolean;
  message: Message;
  attachmentParts: OrderedMessageAttachmentPart[];
  labelImages: string;
  labelAudio: string;
  labelTextAttachments: string;
  onEditTextAttachment?: (part: TextAttachmentPart) => void;
}) => {
  if (isEditing) return null;

  return (
    <MessageOrderedAttachmentParts
      messageId={message.id}
      parts={attachmentParts}
      labelImages={labelImages}
      labelAudio={labelAudio}
      labelTextAttachments={labelTextAttachments}
      onEditTextAttachment={onEditTextAttachment}
    />
  );
};
