import { Trash2, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";

interface DecisionRemoveButtonProps {
  label: string;
  disabled: boolean;
  /** True when the row holds typed text; an empty row loses nothing and is removed at once. */
  hasInput: boolean;
  onRemove: () => void;
}

/** Removes one draft row; a row with entered text is removed only after the user confirms. */
export const DecisionRemoveButton = ({ label, disabled, hasInput, onRemove }: DecisionRemoveButtonProps) => {
  const { t } = useTranslation();
  const [confirming, setConfirming] = useState(false);
  return (
    <>
      {/* lint: destructive-action-variant-exempt - removes an unsaved draft row; nothing stored is deleted */}
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        disabled={disabled}
        aria-label={label}
        onClick={hasInput ? () => setConfirming(true) : onRemove}
      >
        <Trash2 className="h-4 w-4" />
      </Button>
      <IntentAlertDialog
        state={{ open: confirming, onOpenChange: setConfirming }}
        content={{
          intent: "warning",
          icon: TriangleAlert,
          title: t("chat.decision.removeConfirm.title"),
          description: t("chat.decision.removeConfirm.message"),
          cancelLabel: t("chat.decision.removeConfirm.cancel"),
        }}
        actions={{
          primary: {
            label: t("chat.decision.removeConfirm.confirm"),
            variant: "destructive",
            onClick: () => {
              setConfirming(false);
              onRemove();
            },
          },
        }}
      />
    </>
  );
};
