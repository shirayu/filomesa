import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";

interface WorkflowDeleteDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  workflowName: string;
  onConfirm: () => void | Promise<void>;
}

export const WorkflowDeleteDialog = ({ open, onOpenChange, workflowName, onConfirm }: WorkflowDeleteDialogProps) => {
  const { t } = useTranslation();

  return (
    <IntentAlertDialog
      state={{
        open: open,
        onOpenChange: onOpenChange,
      }}
      content={{
        intent: "destructive",
        icon: Trash2,
        title: t("chat.parameters.workflows.dialog.deleteConfirmTitle"),
        description: t("chat.parameters.workflows.dialog.deleteConfirmMessage", { name: workflowName }),
        cancelLabel: t("chat.parameters.workflows.dialog.cancel"),
      }}
      actions={{
        primary: {
          label: t("chat.parameters.workflows.dialog.deleteConfirmAction"),
          variant: "destructive",
          icon: Trash2,
          onClick: () => {
            onOpenChange(false);
            void onConfirm();
          },
        },
      }}
    />
  );
};
