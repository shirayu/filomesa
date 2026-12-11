import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";

interface DeleteMessageDialogProps {
  open: boolean;
  mode: "branch" | "all-branches";
  onOpenChange: (open: boolean) => void;
  onConfirm: () => void;
  isDeleting?: boolean;
  persistedMutationUnavailableReason?: string;
}

export const DeleteMessageDialog = ({
  open,
  mode,
  onOpenChange,
  onConfirm,
  isDeleting,
  persistedMutationUnavailableReason,
}: DeleteMessageDialogProps) => {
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
        title: mode === "all-branches" ? t("chat.delete.confirmTitleAllBranches") : t("chat.delete.confirmTitleBranch"),
        description: (
          <div className="space-y-2">
            <p>
              {mode === "all-branches"
                ? t("chat.delete.confirmMessageAllBranches")
                : t("chat.delete.confirmMessageBranch")}
            </p>
            {persistedMutationUnavailableReason ? <p>{persistedMutationUnavailableReason}</p> : null}
          </div>
        ),
        cancelLabel: t("chat.delete.cancel"),
      }}
      actions={{
        primary: {
          label: t("chat.delete.confirm"),
          loadingLabel: t("common.states.deleting"),
          loading: isDeleting,
          disabled: Boolean(persistedMutationUnavailableReason),
          variant: "destructive",
          icon: Trash2,
          onClick: onConfirm,
        },
      }}
    />
  );
};
