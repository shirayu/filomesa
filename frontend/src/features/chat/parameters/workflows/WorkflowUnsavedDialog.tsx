import { TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";

interface WorkflowUnsavedDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDiscard: () => void;
}

export const WorkflowUnsavedDialog = ({ open, onOpenChange, onDiscard }: WorkflowUnsavedDialogProps) => {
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
        title: t("chat.parameters.workflows.dialog.unsavedTitle"),
        description: t("chat.parameters.workflows.dialog.unsavedMessage"),
        cancelLabel: t("chat.parameters.workflows.dialog.unsavedCancel"),
      }}
      actions={{
        primary: {
          label: t("chat.parameters.workflows.dialog.unsavedDiscard"),
          variant: "destructive",
          onClick: onDiscard,
        },
      }}
    />
  );
};
