import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { AudioPartRenderer } from "./AudioPartRenderer";
import { ImagePartRenderer } from "./ImagePartRenderer";
import { TextAttachmentPartRenderer } from "./TextAttachmentPartRenderer";

export type OrderedMessageAttachmentPart = RenderableImagePart | RenderableInputAudioPart | TextAttachmentPart;

export const MessageOrderedAttachmentParts = ({
  messageId,
  parts,
  labelImages,
  labelAudio,
  labelTextAttachments,
  onEditTextAttachment,
}: {
  messageId: MessageId | null | undefined;
  parts: OrderedMessageAttachmentPart[];
  labelImages: string;
  labelAudio: string;
  labelTextAttachments: string;
  onEditTextAttachment?: (part: TextAttachmentPart) => void;
}) => {
  if (parts.length === 0) return null;

  return (
    <div className="mt-2 flex flex-col items-start gap-2">
      {parts.map((part, index) => {
        const partLabel =
          part.type === "image" ? labelImages : part.type === "input_audio" ? labelAudio : labelTextAttachments;
        if (part.type === "image") {
          return (
            <section key={part.id ?? `${messageId ?? "message"}-image-${index}`} aria-label={partLabel}>
              <ImagePartRenderer part={part} />
            </section>
          );
        }
        if (part.type === "input_audio") {
          return (
            <section key={part.id ?? `${messageId ?? "message"}-audio-${index}`} aria-label={partLabel}>
              <AudioPartRenderer part={part} />
            </section>
          );
        }
        return (
          <section key={part.id ?? `${messageId ?? "message"}-text-attachment-${index}`} aria-label={partLabel}>
            <TextAttachmentPartRenderer part={part} onEditAttachment={onEditTextAttachment} />
          </section>
        );
      })}
    </div>
  );
};
