import { RefreshCw } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import type { PresetUpdateConfirmation } from "./useWorkflowPresetUpdate";

interface WorkflowPresetUpdateConfirmationDialogProps {
  confirmation: PresetUpdateConfirmation;
  onOpenChange: (open: boolean) => void;
  onConfirm: () => void;
}

export const WorkflowPresetUpdateConfirmationDialog = ({
  confirmation,
  onOpenChange,
  onConfirm,
}: WorkflowPresetUpdateConfirmationDialogProps) => {
  const { t } = useTranslation();
  return (
    <IntentAlertDialog
      state={{ open: confirmation !== null, onOpenChange }}
      content={{
        intent: "warning",
        icon: RefreshCw,
        title: t("chat.parameters.workflows.presets.replaceTitle", { name: confirmation?.workflow.name ?? "" }),
        description: (
          <div className="space-y-2">
            <p>{t("chat.parameters.workflows.presets.replaceWarning")}</p>
            <p>{confirmation?.preset.update_note}</p>
            <p>{t("chat.parameters.workflows.presets.replaceTarget", { name: confirmation?.workflow.name })}</p>
          </div>
        ),
        cancelLabel: t("chat.parameters.workflows.dialog.cancel"),
      }}
      actions={{
        primary: {
          label: t("chat.parameters.workflows.presets.replaceButton"),
          variant: "destructive",
          icon: RefreshCw,
          onClick: onConfirm,
        },
      }}
    />
  );
};
