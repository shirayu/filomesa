import { AudioLines, Loader2, RotateCcw, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { MediaExpirationTimer } from "@/components/ui/media-expiration-timer";
import { AttachmentReorderHandle } from "@/features/chat/components/AttachmentReorderHandle";
import { AudioPartRenderer } from "@/features/chat/messages/components/AudioPartRenderer";
import type { EditPendingAudio } from "@/features/chat/messages/editing";
import { getAudioPartIdentity, pendingEditAttachmentKey } from "@/features/chat/messages/editing";
import type { RenderableInputAudioPart } from "@/types/chat";
import type { AudioPartIdentity } from "@/types/semantic-types.gen";
import type { EditAttachmentReorder } from "./EditAttachmentPreview.contracts";

export type EditAudioAttachmentPreviewProps = {
  audio: {
    retainedAudios: RenderableInputAudioPart[];
    pendingAudios: EditPendingAudio[];
  };
  disabled: boolean;
  actions: {
    onRemoveRetainedAudio: (identity: AudioPartIdentity) => void;
    onRemovePendingAudio: (clientId: EditPendingAudio["clientId"]) => void;
    onRetryPendingAudio: (clientId: EditPendingAudio["clientId"]) => void | Promise<void>;
  };
  getPreviewStyle?: (key: string) => { order: number };
  getReorder?: (key: string) => EditAttachmentReorder | undefined;
};

/** Renders retained/pending audio attachment previews as <li> items, split out of
 * EditAttachmentPreview purely by size (not a separate responsibility boundary). */
export const EditAudioAttachmentPreview = ({
  audio: { retainedAudios, pendingAudios },
  disabled,
  actions: { onRemoveRetainedAudio, onRemovePendingAudio, onRetryPendingAudio },
  getPreviewStyle,
  getReorder,
}: EditAudioAttachmentPreviewProps) => {
  const { t } = useTranslation();

  return (
    <>
      {retainedAudios.map((part, index) => {
        const identity = getAudioPartIdentity(part);
        return (
          <li
            key={identity}
            style={getPreviewStyle?.(`source:audio:${identity}`)}
            data-attachment-reorder-index={getReorder?.(`source:audio:${identity}`)?.index}
            className="relative w-[320px] max-w-[calc(100vw-2rem)]"
          >
            {getReorder?.(`source:audio:${identity}`) && !disabled && (
              <AttachmentReorderHandle
                targetSelector="[data-attachment-reorder-index]"
                {...getReorder(`source:audio:${identity}`)!}
              />
            )}
            <AudioPartRenderer part={part} filenameVisibility="always" filenamePlacement="flow" />
            {/* lint: button-size-exempt - round overlay badge matched to the sibling attachment remove controls */}
            <Button
              type="button"
              variant="secondary"
              size="icon"
              className="absolute right-1 top-1 h-7 w-7 rounded-full"
              disabled={disabled}
              onClick={() => onRemoveRetainedAudio(identity)}
              aria-label={t("chat.attachment.removeRetainedImage", { index: index + 1 })}
            >
              <X className="h-4 w-4" />
            </Button>
          </li>
        );
      })}
      {pendingAudios.map((audio) => {
        const retryable = audio.state === "needs_reupload" || (audio.state === "failed" && audio.retryable);
        const failed = audio.state === "failed" || audio.state === "needs_reupload";
        return (
          <li
            key={audio.clientId}
            style={getPreviewStyle?.(pendingEditAttachmentKey("audio", audio.clientId))}
            data-attachment-reorder-index={getReorder?.(pendingEditAttachmentKey("audio", audio.clientId))?.index}
            className="relative flex w-[320px] max-w-[calc(100vw-2rem)] items-center gap-2 rounded border border-border bg-muted/40 p-2"
          >
            {getReorder?.(pendingEditAttachmentKey("audio", audio.clientId)) && !disabled && (
              <AttachmentReorderHandle
                targetSelector="[data-attachment-reorder-index]"
                {...getReorder(pendingEditAttachmentKey("audio", audio.clientId))!}
              />
            )}
            <AudioLines className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            <span className="min-w-0 flex-1 truncate text-sm">{audio.name}</span>
            {audio.state === "uploading" && (
              <div className="flex items-center gap-1" role="status">
                <Loader2 className="h-4 w-4 animate-spin" />
                <span className="sr-only">{t("chat.attachment.uploading", { name: audio.name })}</span>
              </div>
            )}
            {failed && (
              <div className="flex items-center gap-1">
                <AudioLines className="h-4 w-4 text-destructive" />
                {retryable && (
                  // lint: button-size-exempt - matched to the sibling round overlay badge size
                  <Button
                    type="button"
                    variant="secondary"
                    size="icon"
                    className="h-7 w-7"
                    disabled={disabled}
                    onClick={() => void onRetryPendingAudio(audio.clientId)}
                    aria-label={t("chat.attachment.retryUpload", { name: audio.name })}
                  >
                    <RotateCcw className="h-4 w-4" />
                  </Button>
                )}
              </div>
            )}
            {audio.expiresAt && audio.state === "uploaded" && (
              <MediaExpirationTimer expiresAt={audio.expiresAt} className="shrink-0 text-[9px] text-muted-foreground" />
            )}
            {/* lint: button-size-exempt - round overlay badge matched to the sibling attachment remove controls */}
            <Button
              type="button"
              variant="secondary"
              size="icon"
              className="h-7 w-7 shrink-0 rounded-full"
              disabled={disabled}
              onClick={() => onRemovePendingAudio(audio.clientId)}
              aria-label={t("chat.attachment.removeImage", { name: audio.name })}
            >
              <X className="h-4 w-4" />
            </Button>
          </li>
        );
      })}
    </>
  );
};
