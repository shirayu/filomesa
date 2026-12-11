import { AudioLines, ImageIcon, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { ExistingMediaAttachment } from "@/features/chat/attachments/mediaSelection";
import type { SaveResult } from "@/features/chat/attachments/textFileIngestion";
import { AttachmentReorderHandle } from "@/features/chat/components/AttachmentReorderHandle";
import { AudioAttachmentPreview } from "@/features/chat/components/AudioAttachmentPreview";
import { ImageAttachmentPreview } from "@/features/chat/components/ImageAttachmentPreview";
import { TextAttachmentPreview } from "@/features/chat/components/TextAttachmentPreview";
import type { ComposerAttachment } from "@/features/chat/hooks/useComposerAttachments";
import type { ClientAttachmentId } from "@/types/local-ids";

export interface ComposerAttachmentPreviewsProps {
  audio: {
    onRemove: (clientId: ClientAttachmentId) => void;
    onRetry: (clientId: ClientAttachmentId) => void;
  };
  images: {
    onRemove: (clientId: ClientAttachmentId) => void;
    onRetry: (clientId: ClientAttachmentId) => void;
  };
  text: {
    onRemove: (clientId: ClientAttachmentId) => void;
    onRestore: (clientId: ClientAttachmentId) => void;
    onEdit: (clientId: ClientAttachmentId, newText: string, newFilename: string) => SaveResult;
  };
  existing: {
    onRemove: (clientId: ExistingMediaAttachment["clientId"]) => void;
  };
  orderedItems: ComposerAttachment[];
  onReorder: (fromIndex: number, toIndex: number) => void;
}

const ExistingMediaPreview = ({
  item,
  onRemove,
}: {
  item: ExistingMediaAttachment;
  onRemove: (clientId: ExistingMediaAttachment["clientId"]) => void;
}) => {
  const { t } = useTranslation();
  return (
    <div className="relative flex min-h-16 w-64 shrink-0 items-center gap-2 rounded-md border border-border bg-muted p-2">
      {item.kind === "image" && item.previewUrl ? (
        <img
          src={item.previewUrl}
          alt={item.name}
          className="size-12 shrink-0 rounded object-cover"
          draggable={false}
        />
      ) : item.kind === "image" ? (
        <ImageIcon className="mx-3 size-6 shrink-0 text-muted-foreground" aria-hidden="true" />
      ) : (
        <AudioLines className="mx-3 size-6 shrink-0 text-muted-foreground" aria-hidden="true" />
      )}
      <span className="min-w-0 flex-1 truncate text-xs font-medium" title={item.name}>
        {item.name}
      </span>
      <Button
        type="button"
        variant="secondary"
        size="icon-sm"
        className="shrink-0 rounded-full"
        onClick={() => onRemove(item.clientId)}
        aria-label={t("chat.attachment.removeExisting", { name: item.name })}
      >
        <X className="size-3" />
      </Button>
    </div>
  );
};

export function ComposerAttachmentPreviews({
  audio,
  images,
  text,
  existing,
  orderedItems,
  onReorder,
}: ComposerAttachmentPreviewsProps) {
  const { t } = useTranslation();
  if (orderedItems.length === 0) return null;

  return (
    <ul className="mb-2 flex flex-wrap gap-2 px-1 pb-1" aria-label={t("chat.attachment.previewListLabel")}>
      {orderedItems.map((attachment, index) => (
        <li
          key={`${attachment.kind}:${attachment.clientId}`}
          data-composer-attachment-index={index}
          className="flex items-center gap-1"
        >
          <AttachmentReorderHandle
            index={index}
            count={orderedItems.length}
            onReorder={onReorder}
            targetSelector="[data-composer-attachment-index]"
            dataKey="composerAttachmentIndex"
          />
          {attachment.kind === "existing" ? (
            <ExistingMediaPreview item={attachment.item} onRemove={existing.onRemove} />
          ) : attachment.kind === "image" ? (
            <ImageAttachmentPreview images={[attachment.item]} onRemove={images.onRemove} onRetry={images.onRetry} />
          ) : attachment.kind === "audio" ? (
            <AudioAttachmentPreview audios={[attachment.item]} onRemove={audio.onRemove} onRetry={audio.onRetry} />
          ) : (
            <TextAttachmentPreview
              files={[attachment.item]}
              onRemove={text.onRemove}
              onRestore={text.onRestore}
              onEdit={text.onEdit}
            />
          )}
        </li>
      ))}
    </ul>
  );
}
