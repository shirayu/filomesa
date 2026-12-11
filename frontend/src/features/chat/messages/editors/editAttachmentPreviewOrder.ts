import { type EditAttachmentOrderEntry, sourceEditAttachmentKey } from "@/features/chat/messages/editing";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";

const isRenderableImagePart = (part: Message["parts"][number]): part is RenderableImagePart => part.type === "image";

const isRenderableInputAudioPart = (part: Message["parts"][number]): part is RenderableInputAudioPart =>
  part.type === "input_audio";

const isTextAttachmentPart = (part: Message["parts"][number]): part is TextAttachmentPart =>
  part.type === "text_attachment";

const previewKeyForSourcePart = (part: Message["parts"][number]): string | null => {
  if (isRenderableImagePart(part)) return sourceEditAttachmentKey(part);
  if (isRenderableInputAudioPart(part)) return sourceEditAttachmentKey(part);
  if (isTextAttachmentPart(part)) return sourceEditAttachmentKey(part);
  return null;
};

export const buildPreviewOrder = (
  parts: Message["parts"],
  attachmentOrder: readonly EditAttachmentOrderEntry[],
): Map<string, number> => {
  const order = new Map<string, number>();
  if (attachmentOrder.length > 0) {
    attachmentOrder.forEach((entry, index) => {
      order.set(entry.key, index);
    });
    return order;
  }
  let next = 0;
  for (const part of parts) {
    const key = previewKeyForSourcePart(part);
    if (key) order.set(key, next++);
  }
  return order;
};
