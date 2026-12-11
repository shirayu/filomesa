import { ImageIcon, Loader2, RotateCcw, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { MediaExpirationTimer } from "@/components/ui/media-expiration-timer";
import type { AttachedImage } from "@/features/chat/hooks/useImageAttachment.types";
import { cn } from "@/lib/utils";
import type { ClientAttachmentId } from "@/types/local-ids";

interface ImageAttachmentPreviewProps {
  images: AttachedImage[];
  onRemove: (clientId: ClientAttachmentId) => void;
  onRetry?: (clientId: ClientAttachmentId) => void;
  className?: string;
}

/**
 * Thumbnail preview list for attached images
 */
export const ImageAttachmentPreview = ({ images, onRemove, onRetry, className }: ImageAttachmentPreviewProps) => {
  const { t } = useTranslation();

  if (images.length === 0) return null;

  return (
    <ul
      className={cn("flex flex-wrap gap-2 px-1 pb-1 list-none m-0 p-0", className)}
      aria-label={t("chat.attachment.previewListLabel")}
    >
      {images.map((img) => (
        <li
          key={img.clientId}
          className={cn(
            "relative flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-md border border-border bg-muted",
            img.state === "failed" && "border-destructive",
          )}
        >
          {/* Thumbnail image */}
          <img src={img.previewUrl} alt={img.name} className="h-full w-full object-cover" draggable={false} />

          {/* Loading overlay */}
          {img.state === "uploading" && (
            <div className="absolute inset-0 flex items-center justify-center bg-background/70">
              <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
            </div>
          )}

          {/* Error overlay */}
          {img.state === "failed" && (
            <div
              className="absolute inset-0 flex items-center justify-center bg-destructive/20"
              title={img.error ?? t("chat.attachment.uploadFailed")}
            >
              <ImageIcon className="h-5 w-5 text-destructive" />
            </div>
          )}

          {/* Expiration timer shown at the bottom of the thumbnail */}
          {img.expiresAt && img.state === "uploaded" && (
            <div className="absolute bottom-0 left-0 right-0 bg-black/60 px-0.5 py-0.5 text-center">
              <MediaExpirationTimer expiresAt={img.expiresAt} className="text-[9px] text-white leading-none" />
            </div>
          )}

          {img.state === "failed" && img.retryable && onRetry && (
            // lint: button-size-exempt - round overlay badge sized to the 64x64 thumbnail corner, not the icon size scale
            <Button
              type="button"
              variant="secondary"
              size="icon"
              className="absolute left-0.5 top-0.5 h-5 w-5 rounded-full p-0 opacity-90 hover:opacity-100"
              onClick={() => onRetry(img.clientId)}
              aria-label={t("chat.attachment.retryUpload", { name: img.name })}
              title={t("chat.attachment.retryUpload", { name: img.name })}
            >
              <RotateCcw className="h-3 w-3" />
            </Button>
          )}

          {/* Delete button */}
          {/* lint: button-size-exempt - round overlay badge sized to the 64x64 thumbnail corner, not the icon size scale */}
          <Button
            type="button"
            variant="secondary"
            size="icon"
            className="absolute right-0.5 top-0.5 h-5 w-5 rounded-full p-0 opacity-80 hover:opacity-100"
            onClick={() => onRemove(img.clientId)}
            aria-label={t("chat.attachment.removeImage", { name: img.name })}
            id={`remove-attachment-${img.clientId}`}
          >
            <X className="h-3 w-3" />
          </Button>
        </li>
      ))}
    </ul>
  );
};
