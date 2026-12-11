import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import { type CopyFieldsConfig, ModelTransferCopyConfirm, type PendingCopy } from "./ModelTransferCopyConfirm";

export type CopyDialogState = {
  pending: PendingCopy | null;
  fieldsConfig: CopyFieldsConfig;
  isCopying: boolean;
  onCopyConfirm: () => void;
  onCopyCancel: () => void;
};

export type DeleteDialogState = {
  pendingDeleteKeys: ModelAnnotationKey[];
  isDeleting: boolean;
  onDeleteConfirm: () => void;
  onDeleteCancel: () => void;
};

type ModelTransferPanelDialogsProps = {
  copyDialog: CopyDialogState;
  deleteDialog: DeleteDialogState;
};

export const ModelTransferPanelDialogs = ({ copyDialog, deleteDialog }: ModelTransferPanelDialogsProps) => {
  const { pending, fieldsConfig, isCopying, onCopyConfirm, onCopyCancel } = copyDialog;
  const { pendingDeleteKeys, isDeleting, onDeleteConfirm, onDeleteCancel } = deleteDialog;
  const { t } = useTranslation();

  return (
    <>
      {pending && (
        <ModelTransferCopyConfirm
          pending={pending}
          fieldsConfig={fieldsConfig}
          isCopying={isCopying}
          onConfirm={onCopyConfirm}
          onCancel={onCopyCancel}
        />
      )}

      <IntentAlertDialog
        state={{
          open: pendingDeleteKeys.length > 0,
          onOpenChange: (open) => {
            if (!open) onDeleteCancel();
          },
        }}
        content={{
          intent: "destructive",
          icon: Trash2,
          title: t("models.transfer.deleteConfirmTitle"),
          description: t("models.transfer.deleteConfirmDescription", { count: pendingDeleteKeys.length }),
          cancelLabel: t("common.actions.cancel"),
        }}
        actions={{
          primary: {
            label: t("common.actions.delete"),
            variant: "destructive",
            loadingLabel: t("common.states.deleting"),
            loading: isDeleting,
            disabled: isDeleting,
            icon: Trash2,
            onClick: onDeleteConfirm,
          },
        }}
      />
    </>
  );
};
