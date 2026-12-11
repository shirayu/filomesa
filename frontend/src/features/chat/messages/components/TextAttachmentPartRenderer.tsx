import { Download, FileText } from "lucide-react";
import { memo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { downloadBlob } from "@/lib/downloadFile";
import { cn } from "@/lib/utils";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import { parseByteSize } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";

interface TextAttachmentPartRendererProps {
  part: TextAttachmentPart;
  onEditAttachment?: (part: TextAttachmentPart) => void;
  className?: string;
}

const downloadTextAttachment = (part: TextAttachmentPart): void => {
  downloadBlob(part.text, part.filename, "text/plain;charset=utf-8");
};

/**
 * Renders a saved TextAttachmentPart as a chip that expands inline.
 */
export const TextAttachmentPartRenderer = memo(
  ({ part, onEditAttachment, className }: TextAttachmentPartRendererProps) => {
    const { t } = useTranslation();
    const [isOpen, setIsOpen] = useState(false);
    const sizeBytes = parseByteSize(new Blob([part.text]).size);

    return (
      <div className={cn("min-w-0", isOpen ? "w-full basis-full" : "w-48 shrink-0", className)} data-prevent-edit>
        <button
          type="button"
          onClick={() => {
            if (onEditAttachment) {
              onEditAttachment(part);
              return;
            }
            setIsOpen((current) => !current);
          }}
          className="flex w-48 shrink-0 items-start gap-2 rounded-md border border-border bg-muted p-2 text-left hover:bg-muted/70"
          aria-expanded={isOpen}
          aria-label={
            onEditAttachment
              ? t("chat.attachment.editTextFile", { name: part.filename })
              : t("chat.attachment.openTextFilePreview", { name: part.filename })
          }
        >
          <FileText className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-medium" title={part.filename}>
              {part.filename}
            </p>
            <p className="text-[10px] text-muted-foreground">{formatBytes(sizeBytes)}</p>
          </div>
        </button>
        {isOpen && (
          <div className="mt-2 w-full min-w-0 rounded-md border border-border bg-background p-3">
            <div className="mb-2 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium" title={part.filename}>
                  {part.filename}
                </p>
                <p className="text-xs text-muted-foreground">{formatBytes(sizeBytes)}</p>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                <Button variant="outline" size="sm" onClick={() => downloadTextAttachment(part)}>
                  <Download className="size-4" />
                  {t("chat.attachment.downloadTextFile")}
                </Button>
              </div>
            </div>
            <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap break-words rounded-md bg-muted p-4 text-xs">
              {part.text}
            </pre>
          </div>
        )}
      </div>
    );
  },
);
TextAttachmentPartRenderer.displayName = "TextAttachmentPartRenderer";
