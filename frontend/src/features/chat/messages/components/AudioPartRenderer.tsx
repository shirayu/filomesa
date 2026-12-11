import { AudioLines } from "lucide-react";
import { memo } from "react";
import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";
import type { RenderableInputAudioPart } from "@/types/chat";
import {
  type AttachmentFilenamePlacement,
  type AttachmentFilenameVisibility,
  attachmentFilenameClassName,
} from "./attachmentFilename";

interface AudioPartRendererProps {
  part: RenderableInputAudioPart;
  className?: string;
  filenameVisibility?: AttachmentFilenameVisibility;
  filenamePlacement?: AttachmentFilenamePlacement;
}

export const AudioPartRenderer = memo(
  ({ part, className, filenameVisibility = "hover", filenamePlacement = "below" }: AudioPartRendererProps) => {
    const { t } = useTranslation();
    if (!part.display_url) {
      return (
        <div className="group mt-2 inline-flex max-w-md flex-col items-stretch">
          <div
            className={cn(
              "relative flex w-[320px] max-w-[calc(100vw-2rem)] flex-col items-stretch gap-1 rounded border border-dashed border-border bg-muted/40 px-3 py-4 text-sm text-muted-foreground",
              className,
            )}
            role="img"
            aria-label={t("chat.attachment.audioUnavailable")}
          >
            <div className="flex min-h-10 items-center gap-2">
              <AudioLines className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="block truncate">{t("chat.attachment.audioUnavailable")}</span>
            </div>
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

    return (
      <div className="group mt-2 inline-flex max-w-md flex-col items-stretch" data-prevent-edit>
        <div
          className={cn(
            "relative flex w-[320px] max-w-[calc(100vw-2rem)] flex-col items-stretch gap-1 rounded border border-border bg-muted/40 p-2",
            className,
          )}
        >
          <div className="flex min-h-10 items-center gap-2">
            <AudioLines className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
            <audio
              controls
              src={part.display_url}
              className="block h-10 min-w-0 flex-1"
              aria-label={t("chat.attachment.receivedAudio")}
            >
              <track kind="captions" label={t("chat.attachment.receivedAudio")} />
            </audio>
          </div>
          {part.filename && filenameVisibility !== "hidden" && (
            <span className={attachmentFilenameClassName(filenameVisibility, filenamePlacement)} title={part.filename}>
              {part.filename}
            </span>
          )}
        </div>
        <a href={part.full_url ?? part.display_url} target="_blank" rel="noopener noreferrer" className="sr-only">
          {t("chat.attachment.receivedAudio")}
        </a>
      </div>
    );
  },
);
AudioPartRenderer.displayName = "AudioPartRenderer";
