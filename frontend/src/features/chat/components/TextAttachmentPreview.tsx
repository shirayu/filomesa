import { RotateCcw, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { AttachedTextFile, SaveResult } from "@/features/chat/attachments/textFileIngestion";
import { InlineTextAttachmentEditorPanel } from "@/features/chat/components/InlineTextAttachmentEditorPanel";
import { TextAttachmentChip } from "@/features/chat/components/TextAttachmentChip";
import { TextAttachmentDiscardDialog } from "@/features/chat/components/TextAttachmentDiscardDialog";
import { useInlineTextAttachmentEditorSwitch } from "@/features/chat/components/useInlineTextAttachmentEditorSwitch";
import { cn } from "@/lib/utils";
import type { ClientAttachmentId } from "@/types/local-ids";

const SNIPPET_LENGTH = 60;

interface TextAttachmentPreviewProps {
  files: AttachedTextFile[];
  onRemove: (clientId: ClientAttachmentId) => void;
  onRestore: (clientId: ClientAttachmentId) => void;
  onEdit: (clientId: ClientAttachmentId, newText: string, newFilename: string) => SaveResult;
  className?: string;
}

/**
 * Card preview list for attached text files (filename + size + leading snippet).
 * No upload spinner or expiration timer: files are read locally and never
 * leave the browser until the message is sent. Clicking a card opens an
 * inline editor in the composer attachment area.
 */
export const TextAttachmentPreview = ({
  files,
  onRemove,
  onRestore,
  onEdit,
  className,
}: TextAttachmentPreviewProps) => {
  const { t } = useTranslation();
  const {
    activeEditor,
    closeActiveEditor,
    confirmDiscard,
    isDiscardDialogOpen,
    requestOpenEditor,
    setDirty,
    setIsDiscardDialogOpen,
  } = useInlineTextAttachmentEditorSwitch();

  if (files.length === 0) return null;

  return (
    <>
      <ul
        className={cn("flex flex-wrap gap-2 px-1 pb-1 list-none m-0 p-0", className)}
        aria-label={t("chat.attachment.textPreviewListLabel")}
      >
        {files.map((file) => {
          const identity = `composer:${file.clientId}`;
          const isActive = activeEditor?.key === identity;
          return (
            <TextAttachmentChip
              key={identity}
              filename={file.name}
              metadata={{
                sizeBytes: file.sizeBytes,
                snippet: `${file.text.slice(0, SNIPPET_LENGTH)}${file.text.length > SNIPPET_LENGTH ? "…" : ""}`,
              }}
              isActive={isActive}
              onClick={() =>
                requestOpenEditor({
                  key: identity,
                  item: { filename: file.name, text: file.text },
                  onSave: (newText: string, newFilename: string) => onEdit(file.clientId, newText, newFilename),
                })
              }
              actions={
                <>
                  {/* lint: button-size-exempt - round overlay badge sized to the attachment chip corner, not the icon size scale */}
                  <Button
                    type="button"
                    variant="secondary"
                    size="icon"
                    className="absolute right-0.5 top-0.5 h-5 w-5 rounded-full p-0 opacity-80 hover:opacity-100"
                    onClick={(event) => {
                      event.stopPropagation();
                      onRemove(file.clientId);
                    }}
                    aria-label={t("chat.attachment.removeTextFile", { name: file.name })}
                    id={`remove-text-attachment-${file.clientId}`}
                  >
                    <X className="h-3 w-3" />
                  </Button>
                  {/* lint: button-size-exempt - round overlay badge sized to the attachment chip corner, not the icon size scale */}
                  <Button
                    type="button"
                    variant="secondary"
                    size="icon"
                    className="absolute right-0.5 bottom-0.5 h-5 w-5 rounded-full p-0 opacity-80 hover:opacity-100"
                    onClick={(event) => {
                      event.stopPropagation();
                      onRestore(file.clientId);
                    }}
                    aria-label={t("chat.attachment.restoreTextFile", { name: file.name })}
                    title={t("chat.attachment.restoreTextFile", { name: file.name })}
                    id={`restore-text-attachment-${file.clientId}`}
                  >
                    <RotateCcw className="h-3 w-3" />
                  </Button>
                </>
              }
            />
          );
        })}
      </ul>
      {activeEditor && (
        <div className="px-1 pb-1">
          <InlineTextAttachmentEditorPanel
            item={activeEditor.item}
            onSave={activeEditor.onSave}
            onClose={closeActiveEditor}
            onDirtyChange={setDirty}
          />
        </div>
      )}
      <TextAttachmentDiscardDialog
        open={isDiscardDialogOpen}
        onOpenChange={setIsDiscardDialogOpen}
        onDiscard={confirmDiscard}
      />
    </>
  );
};
