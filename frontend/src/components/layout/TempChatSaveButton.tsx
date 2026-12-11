import { Loader2, MessageSquare } from "lucide-react";
import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { useTempChatSaveAction } from "@/hooks/useTempChatSaveAction";

export const TempChatSaveButton = () => {
  const { t } = useTranslation();
  const { invokeSaveAction, saveAction } = useTempChatSaveAction();
  const [isDialogOpen, setIsDialogOpen] = useState(false);

  const handleOpenDialog = useCallback(() => {
    if (saveAction.isDisabled) return;
    setIsDialogOpen(true);
  }, [saveAction.isDisabled]);

  const handleConfirmSave = useCallback(async () => {
    if (saveAction.isDisabled) return;
    const result = await invokeSaveAction();
    if (result.status === "saved") setIsDialogOpen(false);
  }, [invokeSaveAction, saveAction.isDisabled]);

  if (!saveAction.isVisible) return null;

  return (
    <>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={handleOpenDialog}
        disabled={saveAction.isDisabled}
        title={t("chat.actions.saveToChat")}
      >
        {saveAction.isSaving ? <Loader2 className="h-4 w-4 animate-spin" /> : <MessageSquare className="h-4 w-4" />}
        <span className="sr-only">{t("chat.actions.saveToChat")}</span>
      </Button>
      <IntentAlertDialog
        state={{ open: isDialogOpen, onOpenChange: setIsDialogOpen }}
        content={{
          intent: "info",
          icon: MessageSquare,
          title: t("chat.actions.saveToChatConfirmTitle"),
          description: t("chat.actions.saveToChatConfirmMessage"),
          cancelLabel: t("common.actions.cancel"),
        }}
        actions={{
          primary: {
            label: t("chat.actions.saveToChatConfirm"),
            variant: "default",
            loadingLabel: t("chat.actions.savingTempChat"),
            loading: saveAction.isSaving,
            disabled: saveAction.isDisabled,
            icon: MessageSquare,
            onClick: () => void handleConfirmSave(),
          },
        }}
      />
    </>
  );
};
