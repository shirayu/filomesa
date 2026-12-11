import { useCallback, useState } from "react";
import type { SaveResult } from "@/features/chat/attachments/textFileIngestion";
import type { TextAttachmentPreviewItem } from "@/features/chat/components/textAttachmentPreviewItem";

export interface ActiveTextAttachmentEditor {
  key: string;
  item: TextAttachmentPreviewItem;
  onSave: (newText: string, newFilename: string) => SaveResult;
}

export function useInlineTextAttachmentEditorSwitch(onDirtyChange?: (isDirty: boolean) => void) {
  const [activeEditor, setActiveEditor] = useState<ActiveTextAttachmentEditor | null>(null);
  const [isEditorDirty, setIsEditorDirty] = useState(false);
  const [pendingEditor, setPendingEditor] = useState<ActiveTextAttachmentEditor | null>(null);
  const [isDiscardDialogOpen, setIsDiscardDialogOpen] = useState(false);

  const setDirty = useCallback(
    (isDirty: boolean) => {
      setIsEditorDirty(isDirty);
      onDirtyChange?.(isDirty);
    },
    [onDirtyChange],
  );

  const closeActiveEditor = useCallback(() => {
    setActiveEditor(null);
    setDirty(false);
  }, [setDirty]);

  const requestOpenEditor = useCallback(
    (next: ActiveTextAttachmentEditor) => {
      if (activeEditor?.key === next.key) {
        if (isEditorDirty) {
          setPendingEditor(null);
          setIsDiscardDialogOpen(true);
          return;
        }
        closeActiveEditor();
        return;
      }

      if (activeEditor && isEditorDirty) {
        setPendingEditor(next);
        setIsDiscardDialogOpen(true);
        return;
      }

      setActiveEditor(next);
      setDirty(false);
    },
    [activeEditor, closeActiveEditor, isEditorDirty, setDirty],
  );

  const confirmDiscard = useCallback(() => {
    setIsDiscardDialogOpen(false);
    if (pendingEditor) {
      setActiveEditor(pendingEditor);
      setPendingEditor(null);
      setDirty(false);
      return;
    }
    closeActiveEditor();
  }, [closeActiveEditor, pendingEditor, setDirty]);

  return {
    activeEditor,
    closeActiveEditor,
    confirmDiscard,
    isDiscardDialogOpen,
    requestOpenEditor,
    setDirty,
    setIsDiscardDialogOpen,
  };
}
