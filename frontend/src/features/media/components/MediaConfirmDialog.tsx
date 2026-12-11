import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import type { TranslationFunction } from "@/types/translation";
import type { MediaConfirmAction } from "../types/mediaActions";

interface MediaConfirmDialogProps {
  action: MediaConfirmAction | null;
  onOpenChange: (open: boolean) => void;
  onConfirm: () => void;
}

export function MediaConfirmDialog({ action, onOpenChange, onConfirm }: MediaConfirmDialogProps) {
  const { t } = useTranslation();
  const dialog = action ? getConfirmDialog(action, t) : null;

  return (
    <IntentAlertDialog
      state={{
        open: Boolean(action),
        onOpenChange: onOpenChange,
      }}
      content={{
        intent: "destructive",
        icon: Trash2,
        title: dialog?.title ?? "",
        description: dialog?.description,
        cancelLabel: t("common.actions.cancel"),
      }}
      actions={{
        primary: {
          label: dialog?.confirm ?? "",
          variant: "destructive",
          icon: Trash2,
          onClick: () => {
            onOpenChange(false);
            onConfirm();
          },
        },
      }}
    />
  );
}

function getConfirmDialog(action: MediaConfirmAction, t: TranslationFunction) {
  if (action.kind === "deleteItem") {
    const name = action.item.display_name;
    return {
      title: t("media.dialogs.deleteMedia.title"),
      description: t("media.dialogs.deleteMedia.description", { name }),
      confirm: t("media.dialogs.deleteMedia.confirm"),
    };
  }
  if (action.kind === "deletePending") {
    return {
      title: t("media.dialogs.deletePending.title"),
      description: t("media.dialogs.deletePending.description"),
      confirm: t("media.dialogs.deletePending.confirm"),
    };
  }
  if (action.kind === "cleanupUnused") {
    return {
      title: t("media.dialogs.cleanupUnused.title"),
      description: t("media.dialogs.cleanupUnused.description", { count: action.count }),
      confirm: t("media.dialogs.cleanupUnused.confirm"),
    };
  }
  return {
    title: t("media.dialogs.cleanupPending.title"),
    description: t("media.dialogs.cleanupPending.description", { count: action.count }),
    confirm: t("media.dialogs.cleanupPending.confirm"),
  };
}
