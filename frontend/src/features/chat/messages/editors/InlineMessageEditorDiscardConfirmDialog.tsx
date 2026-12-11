import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";

export type InlineMessageEditorDiscardDialog = {
  isOpen: boolean;
  onConfirm: () => void;
  onOpenChange: (open: boolean) => void;
};

export const InlineMessageEditorDiscardConfirmDialog = ({
  discardDialog,
}: {
  discardDialog: InlineMessageEditorDiscardDialog;
}) => {
  const { t } = useTranslation();
  return (
    <IntentAlertDialog
      state={{
        open: discardDialog.isOpen,
        onOpenChange: discardDialog.onOpenChange,
      }}
      content={{
        intent: "destructive",
        icon: Trash2,
        title: t("chat.edit.discardConfirmTitle"),
        description: t("chat.edit.discardConfirmMessageWithAttachments"),
        cancelLabel: t("common.actions.cancel"),
      }}
      actions={{
        primary: {
          label: t("chat.edit.discard"),
          variant: "destructive",
          icon: Trash2,
          onClick: discardDialog.onConfirm,
        },
      }}
    />
  );
};
