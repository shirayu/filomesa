import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { useDeleteProvider } from "@/hooks/api/useProviders";
import type { ProviderResponse } from "@/types/api/types.gen";

interface DeleteProviderDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  provider: ProviderResponse;
  onSuccess: () => void;
}

export const DeleteProviderDialog = ({ open, onOpenChange, provider, onSuccess }: DeleteProviderDialogProps) => {
  const { t } = useTranslation();
  const deleteProviderMutation = useDeleteProvider();

  const handleDelete = () => {
    if (!provider.id) {
      return;
    }
    deleteProviderMutation.mutate(provider.id, {
      onSuccess: () => {
        onSuccess();
      },
    });
  };

  return (
    <IntentAlertDialog
      state={{
        open: open,
        onOpenChange: onOpenChange,
      }}
      content={{
        intent: "destructive",
        icon: Trash2,
        title: t("providers.delete.title"),
        description: t("providers.delete.confirmMessage", { name: provider.name, id: provider.id }),
        cancelLabel: t("common.actions.cancel"),
      }}
      actions={{
        primary: {
          label: t("common.actions.delete"),
          loadingLabel: t("common.states.deleting"),
          loading: deleteProviderMutation.isPending,
          variant: "destructive",
          icon: Trash2,
          onClick: handleDelete,
        },
      }}
    />
  );
};
