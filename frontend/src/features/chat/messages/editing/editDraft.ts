import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { AUDIO_MAX_PER_MESSAGE, IMAGE_MAX_PER_MESSAGE } from "@/types/api/contracts.gen";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";
import {
  type AudioPartIdentity,
  type ImagePartIdentity,
  type TextAttachmentIdentity,
  trustedAudioPartIdentity,
  trustedImagePartIdentity,
  trustedTextAttachmentIdentity,
} from "@/types/semantic-types.gen";
import type { MessageEditDraft } from "./contracts";

export const extractImageParts = (message: Message): RenderableImagePart[] =>
  (message.parts?.filter((part): part is RenderableImagePart => part.type === "image") ?? []).map((part) => ({
    ...part,
  }));

export const getImagePartIdentity = (part: RenderableImagePart): ImagePartIdentity =>
  trustedImagePartIdentity(part.id ? `id:${part.id}` : `media_asset_id:${part.media_asset_id}`);

export const haveSameImageParts = (
  left: readonly RenderableImagePart[],
  right: readonly RenderableImagePart[],
): boolean =>
  left.length === right.length &&
  left.every((part, index) => {
    const other = right[index];
    return other !== undefined && getImagePartIdentity(part) === getImagePartIdentity(other);
  });

export const extractAudioParts = (message: Message): RenderableInputAudioPart[] =>
  (message.parts?.filter((part): part is RenderableInputAudioPart => part.type === "input_audio") ?? []).map(
    (part) => ({ ...part }),
  );

export const getAudioPartIdentity = (part: RenderableInputAudioPart): AudioPartIdentity =>
  trustedAudioPartIdentity(part.id ? `id:${part.id}` : `media_asset_id:${part.media_asset_id}`);

export const haveSameAudioParts = (
  left: readonly RenderableInputAudioPart[],
  right: readonly RenderableInputAudioPart[],
): boolean =>
  left.length === right.length &&
  left.every((part, index) => {
    const other = right[index];
    return other !== undefined && getAudioPartIdentity(part) === getAudioPartIdentity(other);
  });

export const extractTextAttachmentParts = (message: Message): TextAttachmentPart[] =>
  (message.parts?.filter((part): part is TextAttachmentPart => part.type === "text_attachment") ?? []).map((part) => ({
    ...part,
  }));

export const getTextAttachmentPartIdentity = (part: TextAttachmentPart): TextAttachmentIdentity =>
  trustedTextAttachmentIdentity(part.id ? `id:${part.id}` : `filename:${part.filename}`);

export const haveSameTextAttachmentParts = (
  left: readonly TextAttachmentPart[],
  right: readonly TextAttachmentPart[],
): boolean =>
  left.length === right.length &&
  left.every((part, index) => {
    const other = right[index];
    if (other === undefined) return false;
    return (
      getTextAttachmentPartIdentity(part) === getTextAttachmentPartIdentity(other) &&
      part.text === other.text &&
      part.filename === other.filename
    );
  });

export const createMessageEditDraft = (message: Message): MessageEditDraft => ({
  textContent: extractDisplayText(message),
  retainedImageParts: extractImageParts(message),
  pendingImages: [],
  retainedAudioParts: extractAudioParts(message),
  pendingAudios: [],
  retainedTextAttachmentParts: extractTextAttachmentParts(message),
  pendingTextFiles: [],
});

export const isMessageEditDraftDirty = (source: Message, draft: MessageEditDraft): boolean =>
  draft.textContent !== extractDisplayText(source) ||
  !haveSameImageParts(extractImageParts(source), draft.retainedImageParts) ||
  draft.pendingImages.length > 0 ||
  !haveSameAudioParts(extractAudioParts(source), draft.retainedAudioParts) ||
  draft.pendingAudios.length > 0 ||
  !haveSameTextAttachmentParts(extractTextAttachmentParts(source), draft.retainedTextAttachmentParts) ||
  draft.pendingTextFiles.length > 0;

export const isEditedContentValid = (
  textContent: string,
  imageParts: readonly RenderableImagePart[],
  textAttachmentParts: readonly TextAttachmentPart[] = [],
  audioParts: readonly RenderableInputAudioPart[] = [],
): boolean =>
  (textContent.trim().length > 0 || imageParts.length > 0 || textAttachmentParts.length > 0 || audioParts.length > 0) &&
  imageParts.length <= IMAGE_MAX_PER_MESSAGE &&
  audioParts.length <= AUDIO_MAX_PER_MESSAGE;
