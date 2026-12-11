import { KeyRound } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { useDeactivateApiKey } from "@/hooks/api/useApiKeys";
import type { ApiKeyInfo } from "@/types/api/types.gen";

interface DeactivateApiKeyDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  apiKey: ApiKeyInfo | null;
  onSuccess?: () => void;
}

export const DeactivateApiKeyDialog = ({ open, onOpenChange, apiKey, onSuccess }: DeactivateApiKeyDialogProps) => {
  const { t } = useTranslation();
  const deactivateApiKeyMutation = useDeactivateApiKey();

  const handleDeactivate = () => {
    if (!apiKey) return;

    deactivateApiKeyMutation.mutate(apiKey.id, {
      onSuccess: () => {
        onOpenChange(false);
        onSuccess?.();
      },
    });
  };

  if (!apiKey) {
    return null;
  }

  return (
    <IntentAlertDialog
      state={{
        open: open,
        onOpenChange: onOpenChange,
      }}
      content={{
        intent: "destructive",
        icon: KeyRound,
        title: t("apiKeys.deactivate.title"),
        description: t("apiKeys.deactivate.message", { name: apiKey.name }),
        cancelLabel: t("apiKeys.deactivate.cancel"),
      }}
      actions={{
        primary: {
          label: t("apiKeys.deactivate.confirm"),
          loadingLabel: t("common.states.saving"),
          loading: deactivateApiKeyMutation.isPending,
          variant: "destructive",
          icon: KeyRound,
          onClick: handleDeactivate,
        },
      }}
    />
  );
};
