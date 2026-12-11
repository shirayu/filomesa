import { FileText } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import { cn } from "@/lib/utils";
import type { ByteSize, TextAttachmentFilename } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";

interface TextAttachmentChipProps {
  filename: TextAttachmentFilename;
  isActive?: boolean;
  metadata?: { sizeBytes?: ByteSize; snippet?: string };
  widthClassName?: string;
  listItem?: { style?: CSSProperties; reorderIndex?: number; leading?: ReactNode };
  onClick: () => void;
  actions?: ReactNode;
}

export function TextAttachmentChip({
  filename,
  isActive = false,
  metadata,
  widthClassName = "w-48",
  listItem,
  onClick,
  actions,
}: TextAttachmentChipProps) {
  return (
    <li
      className={cn(
        "relative shrink-0 rounded-md",
        widthClassName,
        isActive && "bg-primary/10 ring-2 ring-primary ring-offset-1",
      )}
      style={listItem?.style}
      data-attachment-reorder-index={listItem?.reorderIndex}
    >
      {listItem?.leading}
      <button
        type="button"
        aria-current={isActive ? "true" : undefined}
        onClick={onClick}
        className={cn(
          "flex w-full items-start gap-2 rounded-md border border-border bg-muted p-2 pr-6 text-left hover:bg-muted/70",
          isActive && "border-primary bg-primary/10 hover:bg-primary/15",
        )}
      >
        <FileText className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
        <div className="min-w-0 flex-1">
          <p className="truncate text-xs font-medium" title={filename}>
            {filename}
          </p>
          {metadata?.sizeBytes !== undefined && (
            <p className="text-[10px] text-muted-foreground">{formatBytes(metadata.sizeBytes)}</p>
          )}
          {metadata?.snippet !== undefined && (
            <p className="mt-1 line-clamp-2 text-[10px] text-muted-foreground">{metadata.snippet}</p>
          )}
        </div>
      </button>
      {actions}
    </li>
  );
}
