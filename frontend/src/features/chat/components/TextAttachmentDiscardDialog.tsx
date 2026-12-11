import { TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";

interface TextAttachmentDiscardDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDiscard: () => void;
}

/**
 * Confirms discarding unsaved text attachment editor changes before an
 * intercepted close (Esc, outside click, close button, or Cancel-with-changes).
 * UI only: the dirty judgment that decides whether to show this dialog lives
 * in useTextAttachmentEditorState's requestClose(), not here. Modeled on
 * WorkflowUnsavedDialog.tsx, the existing discard-confirmation precedent.
 */
export function TextAttachmentDiscardDialog({ open, onOpenChange, onDiscard }: TextAttachmentDiscardDialogProps) {
  const { t } = useTranslation();

  return (
    <IntentAlertDialog
      state={{
        open: open,
        onOpenChange: onOpenChange,
      }}
      content={{
        intent: "warning",
        icon: TriangleAlert,
        title: t("chat.attachment.editor.discardTitle"),
        description: t("chat.attachment.editor.discardMessage"),
        cancelLabel: t("chat.attachment.editor.discardCancel"),
      }}
      actions={{
        primary: {
          label: t("chat.attachment.editor.discardConfirm"),
          variant: "destructive",
          onClick: onDiscard,
        },
      }}
    />
  );
}
