import { Maximize2, Shrink } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import type { TextAttachmentSyntax } from "@/features/chat/attachments/textAttachmentSyntax";
import { parseByteSize } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";
import { TextAttachmentSyntaxCombobox } from "./TextAttachmentSyntaxCombobox";

type TextAttachmentEditorValue = {
  filename: string;
  sizeBytesSource: string;
  syntax: TextAttachmentSyntax;
};

type TextAttachmentEditorHeaderProps = {
  value: TextAttachmentEditorValue;
  actions: {
    onFilenameChange: (value: string) => void;
    onSyntaxChange: (value: TextAttachmentSyntax) => void;
    onToggleExpanded: () => void;
  };
  view: {
    isExpanded: boolean;
    showExpandToggle?: boolean;
    layout?: "sheet" | "inline";
  };
};

/**
 * Filename input, byte-size display, and the expand/shrink toggle button.
 * Presentation only: does not validate the filename (that is the save
 * path's job, in textFileIngestion.ts's validateEditedFilename) and does not
 * know how isExpanded affects the surrounding container.
 */
export function TextAttachmentEditorHeader({
  value: { filename, sizeBytesSource, syntax },
  actions: { onFilenameChange, onSyntaxChange, onToggleExpanded },
  view: { isExpanded, showExpandToggle = true, layout = "sheet" },
}: TextAttachmentEditorHeaderProps) {
  const { t } = useTranslation();
  const sizeBytes = parseByteSize(new Blob([sizeBytesSource]).size);
  // lint: primitive-type-exempt - DOM control identifier
  const filenameInputId = "text-attachment-editor-filename";
  const Header = layout === "sheet" ? SheetHeader : "div";
  const Title = layout === "sheet" ? SheetTitle : "h3";
  const Description = layout === "sheet" ? SheetDescription : "p";

  return (
    <Header className={layout === "sheet" ? undefined : "min-w-0"}>
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <Title className="sr-only">{filename}</Title>
        <div className="min-w-0 flex-1 basis-full sm:basis-0">
          <Label htmlFor={filenameInputId} className="sr-only">
            {t("chat.attachment.editor.filenameLabel")}
          </Label>
          <Input
            id={filenameInputId}
            value={filename}
            onChange={(event) => onFilenameChange(event.target.value)}
            className="h-8"
          />
        </div>
        <Description className="shrink-0 whitespace-nowrap text-xs text-muted-foreground">
          {formatBytes(sizeBytes)}
        </Description>
        <TextAttachmentSyntaxCombobox
          value={syntax}
          onValueChange={onSyntaxChange}
          className="h-8 min-w-0 flex-1 sm:w-36 sm:flex-none"
        />
        {showExpandToggle && (
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="shrink-0"
            onClick={onToggleExpanded}
            aria-label={isExpanded ? t("chat.attachment.editor.shrink") : t("chat.attachment.editor.expand")}
            title={isExpanded ? t("chat.attachment.editor.shrink") : t("chat.attachment.editor.expand")}
          >
            {isExpanded ? <Shrink className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
          </Button>
        )}
      </div>
    </Header>
  );
}
