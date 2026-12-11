import { ShieldAlert } from "lucide-react";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import type { ModelResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import type { TranslationFunction } from "@/types/translation";

export const ReleaseAllModelLeasesDialog = ({
  modelId,
  models,
  loading,
  conflict,
  onConfirm,
  onClose,
  t,
}: {
  modelId: WireModelId | null;
  models: ModelResponse[];
  loading: boolean;
  conflict: boolean;
  onConfirm: () => void;
  onClose: () => void;
  t: TranslationFunction;
}) => {
  const modelName = models.find((model) => model.id === modelId)?.name ?? modelId ?? "";

  return (
    <IntentAlertDialog
      state={{ open: modelId !== null, onOpenChange: (open) => !open && onClose() }}
      content={{
        intent: "warning",
        icon: ShieldAlert,
        title: t("chat.models.releaseAllTitle"),
        description: `${t("chat.models.releaseAllDescription", { model: modelName })}${conflict ? ` ${t("chat.models.releaseAllConflict")}` : ""}`,
        cancelLabel: t("chat.models.cancel"),
      }}
      actions={{
        primary: {
          label: t("chat.models.releaseAllAction"),
          onClick: onConfirm,
          variant: "destructive",
          loading,
          loadingLabel: t("chat.models.releaseAllLoading"),
        },
      }}
    />
  );
};
