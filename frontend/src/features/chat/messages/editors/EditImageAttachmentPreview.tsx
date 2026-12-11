import { ImageIcon, Loader2, RotateCcw, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { MediaExpirationTimer } from "@/components/ui/media-expiration-timer";
import { AttachmentReorderHandle } from "@/features/chat/components/AttachmentReorderHandle";
import { attachmentFilenameClassName } from "@/features/chat/messages/components/attachmentFilename";
import { ImagePartRenderer } from "@/features/chat/messages/components/ImagePartRenderer";
import { getImagePartIdentity, pendingEditAttachmentKey } from "@/features/chat/messages/editing";
import type { EditAttachmentPreviewProps, EditAttachmentReorder } from "./EditAttachmentPreview.contracts";

type EditImageAttachmentPreviewProps = {
  image: EditAttachmentPreviewProps["image"];
  disabled: boolean;
  getPreviewStyle: (key: string) => { order: number };
  getReorder?: (key: string) => EditAttachmentReorder | undefined;
};

export const EditImageAttachmentPreview = ({
  image,
  disabled,
  getPreviewStyle,
  getReorder,
}: EditImageAttachmentPreviewProps) => {
  const { t } = useTranslation();
  const { retainedImageParts, pendingImages } = image.state;
  const { removeRetained, removePending, retryPending } = image.actions;

  return (
    <>
      {retainedImageParts.map((part, index) => {
        const identity = getImagePartIdentity(part);
        return (
          <li
            key={identity}
            style={getPreviewStyle(`source:image:${identity}`)}
            data-attachment-reorder-index={getReorder?.(`source:image:${identity}`)?.index}
            className="relative flex w-fit flex-col items-start"
          >
            {getReorder?.(`source:image:${identity}`) && !disabled && (
              <AttachmentReorderHandle
                targetSelector="[data-attachment-reorder-index]"
                {...getReorder(`source:image:${identity}`)!}
              />
            )}
            <div className="relative h-24 w-24 overflow-hidden rounded-md border border-border bg-muted">
              <ImagePartRenderer
                part={part}
                filenameVisibility="hidden"
                containerClassName="m-0 h-full w-full"
                className="m-0 h-full w-full border-0 [&_img]:h-full [&_img]:w-full [&_img]:object-cover"
              />
            </div>
            {/* lint: button-size-exempt - round overlay badge matches the sibling audio attachment remove control */}
            <Button
              type="button"
              variant="secondary"
              size="icon"
              className="absolute right-1 top-1 z-20 h-7 w-7 rounded-full"
              disabled={disabled}
              onClick={() => removeRetained(identity)}
              aria-label={t("chat.attachment.removeRetainedImage", { index: index + 1 })}
            >
              <X className="h-4 w-4" />
            </Button>
            {part.filename && (
              <span className={attachmentFilenameClassName("always", "thumbnail")} title={part.filename}>
                {part.filename}
              </span>
            )}
          </li>
        );
      })}
      {pendingImages.map((image) => {
        const retryable = image.state === "needs_reupload" || (image.state === "failed" && image.retryable);
        const failed = image.state === "failed" || image.state === "needs_reupload";
        return (
          <li
            key={image.clientId}
            style={getPreviewStyle(pendingEditAttachmentKey("image", image.clientId))}
            data-attachment-reorder-index={getReorder?.(pendingEditAttachmentKey("image", image.clientId))?.index}
            className="relative flex w-fit flex-col items-start"
          >
            {getReorder?.(pendingEditAttachmentKey("image", image.clientId)) && !disabled && (
              <AttachmentReorderHandle
                targetSelector="[data-attachment-reorder-index]"
                {...getReorder(pendingEditAttachmentKey("image", image.clientId))!}
              />
            )}
            <div className="relative h-24 w-24 overflow-hidden rounded-md border border-border bg-muted">
              <img src={image.previewUrl} alt={image.name} className="h-full w-full object-cover" draggable={false} />
              {image.state === "uploading" && (
                <div className="absolute inset-0 flex items-center justify-center bg-background/70" role="status">
                  <Loader2 className="h-5 w-5 animate-spin" />
                  <span className="sr-only">{t("chat.attachment.uploading", { name: image.name })}</span>
                </div>
              )}
              {failed && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-destructive/20">
                  <ImageIcon className="h-5 w-5 text-destructive" />
                  {retryable && (
                    // lint: button-size-exempt - centered over a 96x96 thumbnail, matched to the sibling round overlay badge size
                    <Button
                      type="button"
                      variant="secondary"
                      size="icon"
                      className="h-7 w-7"
                      disabled={disabled}
                      onClick={() => void retryPending(image.clientId)}
                      aria-label={t("chat.attachment.retryUpload", { name: image.name })}
                    >
                      <RotateCcw className="h-4 w-4" />
                    </Button>
                  )}
                </div>
              )}
              {image.expiresAt && image.state === "uploaded" && (
                <MediaExpirationTimer
                  expiresAt={image.expiresAt}
                  className="absolute bottom-0 left-0 right-0 bg-black/60 text-center text-[9px] text-white"
                />
              )}
            </div>
            {/* lint: button-size-exempt - round overlay badge matches the sibling audio attachment remove control */}
            <Button
              type="button"
              variant="secondary"
              size="icon"
              className="absolute right-1 top-1 z-20 h-7 w-7 rounded-full"
              disabled={disabled}
              onClick={() => removePending(image.clientId)}
              aria-label={t("chat.attachment.removeImage", { name: image.name })}
            >
              <X className="h-4 w-4" />
            </Button>
            <span className={attachmentFilenameClassName("always", "thumbnail")} title={image.name}>
              {image.name}
            </span>
          </li>
        );
      })}
    </>
  );
};
