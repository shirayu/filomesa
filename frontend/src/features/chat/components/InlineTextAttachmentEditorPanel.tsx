import { lazy, Suspense, useEffect, useState } from "react";
import type { SaveResult } from "@/features/chat/attachments/textFileIngestion";
import { TextAttachmentDiscardDialog } from "@/features/chat/components/TextAttachmentDiscardDialog";
import type { TextAttachmentPreviewItem } from "@/features/chat/components/textAttachmentPreviewItem";
import { useTextAttachmentEditorState } from "@/features/chat/components/useTextAttachmentEditorState";

interface InlineTextAttachmentEditorPanelProps {
  item: TextAttachmentPreviewItem;
  onSave: (newText: string, newFilename: string) => SaveResult;
  onClose: () => void;
  onDirtyChange: (isDirty: boolean) => void;
}

const EditableTextAttachmentBody = lazy(async () => {
  const mod = await import("@/features/chat/components/EditableTextAttachmentBody");
  return { default: mod.EditableTextAttachmentBody };
});

export function InlineTextAttachmentEditorPanel({
  item,
  onSave,
  onClose,
  onDirtyChange,
}: InlineTextAttachmentEditorPanelProps) {
  const editor = useTextAttachmentEditorState(item, onSave);
  const [isDiscardDialogOpen, setIsDiscardDialogOpen] = useState(false);

  useEffect(() => {
    onDirtyChange(editor.isDirty);
  }, [editor.isDirty, onDirtyChange]);

  useEffect(() => {
    return () => onDirtyChange(false);
  }, [onDirtyChange]);

  const requestClose = () => {
    const result = editor.requestClose();
    if (result.needsConfirmation) {
      setIsDiscardDialogOpen(true);
      return;
    }
    onClose();
  };

  const handleConfirmDiscard = () => {
    setIsDiscardDialogOpen(false);
    editor.resetDraft();
    onClose();
  };

  return (
    <div className="min-w-0 rounded-md border border-border bg-background p-3">
      <Suspense fallback={null}>
        <EditableTextAttachmentBody
          editor={editor}
          onRequestClose={requestClose}
          onSaved={onClose}
          layout="inline"
          showExpandToggle
        />
      </Suspense>
      <TextAttachmentDiscardDialog
        open={isDiscardDialogOpen}
        onOpenChange={setIsDiscardDialogOpen}
        onDiscard={handleConfirmDiscard}
      />
    </div>
  );
}
