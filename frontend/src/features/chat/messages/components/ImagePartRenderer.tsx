import { ImageOff } from "lucide-react";
import { memo, useCallback, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { ImageLightboxOverlay } from "@/components/ui/image-lightbox-overlay";
import { useRegisterModalActivity } from "@/components/ui/modal-activity";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { cn } from "@/lib/utils";
import type { RenderableImagePart } from "@/types/chat";
import {
  type AttachmentFilenamePlacement,
  type AttachmentFilenameVisibility,
  attachmentFilenameClassName,
} from "./attachmentFilename";

interface ImagePartRendererProps {
  part: RenderableImagePart;
  className?: string;
  containerClassName?: string;
  filenameVisibility?: AttachmentFilenameVisibility;
  filenamePlacement?: AttachmentFilenamePlacement;
}

export const ImagePartRenderer = memo(
  ({
    part,
    className,
    containerClassName,
    filenameVisibility = "hover",
    filenamePlacement = "below",
  }: ImagePartRendererProps) => {
    const { t } = useTranslation();
    const [currentUrl, setCurrentUrl] = useState<string | null>(part.display_url ?? null);
    const [isUnavailable, setIsUnavailable] = useState(false);
    const [isLightboxOpen, setIsLightboxOpen] = useState(false);
    useRegisterModalActivity(isLightboxOpen);
    const [lightboxUrl, setLightboxUrl] = useState<string | null>(null);
    const failedPartIdsRef = useRef<Record<string, true>>({});

    useAdjustStateOnChange(part, () => {
      setCurrentUrl(part.display_url ?? null);
      setIsUnavailable(false);
    });

    const handleImageError = useCallback(() => {
      const partId = part.id;
      if (partId) failedPartIdsRef.current[partId] = true;
      setIsUnavailable(true);
    }, [part]);

    const handleOpenLightbox = useCallback(() => {
      setLightboxUrl(part.full_url ?? currentUrl);
      setIsLightboxOpen(true);
    }, [part, currentUrl]);

    const handleLightboxImageError = useCallback(() => setLightboxUrl(null), []);

    if (!currentUrl || isUnavailable) {
      return (
        <div
          className={cn(
            "group mt-2 inline-flex max-w-md flex-col items-stretch",
            "relative",
            filenameVisibility === "hidden" && "m-0 h-full w-full",
            containerClassName,
          )}
        >
          <div
            className={cn(
              "relative flex min-h-24 max-w-md items-center justify-center gap-2 rounded border border-dashed border-border bg-muted/40 px-3 py-4 text-sm text-muted-foreground",
              className,
            )}
            role="img"
            aria-label={t("chat.attachment.imageUnavailable")}
          >
            <ImageOff className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="block truncate">{t("chat.attachment.imageUnavailable")}</span>
            {part.filename && filenameVisibility !== "hidden" && (
              <span
                className={attachmentFilenameClassName(filenameVisibility, filenamePlacement)}
                title={part.filename}
              >
                {part.filename}
              </span>
            )}
          </div>
        </div>
      );
    }

    const newTabUrl = part.full_url ?? currentUrl;

    return (
      <>
        <div
          className={cn(
            "group mt-2 inline-flex max-w-full flex-col items-start",
            "relative",
            filenameVisibility === "hidden" && "m-0 h-full w-full",
            containerClassName,
          )}
        >
          <a
            href={newTabUrl}
            target="_blank"
            rel="noopener noreferrer"
            onClick={(event) => {
              event.preventDefault();
              void handleOpenLightbox();
            }}
            className={cn(
              "relative inline-block max-h-48 max-w-full rounded border border-border text-left align-top cursor-zoom-in w-auto h-auto",
              className,
            )}
            aria-label={t("chat.attachment.zoomImage") || "Zoom image"}
          >
            <img
              src={currentUrl}
              alt={t("chat.attachment.imageAlt")}
              className="block max-h-48 max-w-full object-contain transition-all hover:brightness-95"
              loading="lazy"
              decoding="async"
              referrerPolicy="no-referrer"
              draggable={false}
              onError={handleImageError}
            />
            {part.filename && filenameVisibility !== "hidden" && (
              <span
                className={attachmentFilenameClassName(filenameVisibility, filenamePlacement)}
                title={part.filename}
              >
                {part.filename}
              </span>
            )}
          </a>
        </div>

        {isLightboxOpen && (
          <ImageLightboxOverlay
            imageUrl={lightboxUrl}
            imageAlt={t("chat.attachment.imageAlt")}
            dialogLabel={t("chat.attachment.lightboxLabel") || "Image view"}
            closeLabel={t("chat.attachment.closeLightbox") || "Close"}
            onClose={() => setIsLightboxOpen(false)}
            onImageError={handleLightboxImageError}
          />
        )}
      </>
    );
  },
);
ImagePartRenderer.displayName = "ImagePartRenderer";
