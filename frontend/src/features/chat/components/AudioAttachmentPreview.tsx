import { AudioLines, Loader2, RotateCcw, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { MediaExpirationTimer } from "@/components/ui/media-expiration-timer";
import type { AttachedAudio } from "@/features/chat/hooks/useAudioAttachment.types";
import { cn } from "@/lib/utils";
import type { ClientAttachmentId } from "@/types/local-ids";

interface AudioAttachmentPreviewProps {
  audios: AttachedAudio[];
  onRemove: (clientId: ClientAttachmentId) => void;
  onRetry?: (clientId: ClientAttachmentId) => void;
  className?: string;
}

export const AudioAttachmentPreview = ({ audios, onRemove, onRetry, className }: AudioAttachmentPreviewProps) => {
  const { t } = useTranslation();
  if (audios.length === 0) return null;

  return (
    <ul
      className={cn("flex flex-wrap gap-2 px-1 pb-1 list-none m-0 p-0", className)}
      aria-label={t("chat.attachment.audioPreviewListLabel")}
    >
      {audios.map((audio) => (
        <li
          key={audio.clientId}
          className={cn(
            "relative flex w-64 shrink-0 items-center gap-2 rounded-md border border-border bg-muted p-2",
            audio.state === "failed" && "border-destructive",
          )}
        >
          <AudioLines className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-medium" title={audio.name}>
              {audio.name}
            </p>
            <audio controls src={audio.previewUrl} className="mt-1 h-8 w-full" aria-label={audio.name}>
              <track kind="captions" label={audio.name} />
            </audio>
            {audio.state === "uploading" && (
              <span className="flex items-center gap-1 text-[10px] text-muted-foreground">
                <Loader2 className="h-3 w-3 animate-spin" />
                {t("chat.attachment.uploading", { name: audio.name })}
              </span>
            )}
            {audio.state === "failed" && (
              <span className="text-[10px] text-destructive">{audio.error ?? t("chat.attachment.uploadFailed")}</span>
            )}
            {audio.expiresAt && audio.state === "uploaded" && (
              <MediaExpirationTimer expiresAt={audio.expiresAt} className="text-[9px] text-muted-foreground" />
            )}
          </div>
          {audio.state === "failed" && audio.retryable && onRetry && (
            // lint: button-size-exempt - compact retry badge matches the attachment card control scale
            <Button
              type="button"
              variant="secondary"
              size="icon"
              className="h-5 w-5 shrink-0 rounded-full p-0"
              onClick={() => onRetry(audio.clientId)}
              aria-label={t("chat.attachment.retryUpload", { name: audio.name })}
            >
              <RotateCcw className="h-3 w-3" />
            </Button>
          )}
          {/* lint: button-size-exempt - compact remove badge matches the attachment card control scale */}
          <Button
            type="button"
            variant="secondary"
            size="icon"
            className="h-5 w-5 shrink-0 rounded-full p-0"
            onClick={() => onRemove(audio.clientId)}
            aria-label={t("chat.attachment.removeAudio", { name: audio.name })}
            id={`remove-audio-attachment-${audio.clientId}`}
          >
            <X className="h-3 w-3" />
          </Button>
        </li>
      ))}
    </ul>
  );
};
