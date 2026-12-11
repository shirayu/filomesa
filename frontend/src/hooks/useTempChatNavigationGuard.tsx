import { MessageSquare, RotateCcw, Trash2, TriangleAlert } from "lucide-react";
import { createContext, type ReactNode, useCallback, useContext, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import type { ComposerDirtyState } from "./useComposerDirty";
import { useComposerDirty } from "./useComposerDirty";
import { useNavigationLeaveGuard } from "./useNavigationLeaveGuard";
import { useTempChatReset } from "./useTempChatReset";
import { useTempChatSaveAction } from "./useTempChatSaveAction";

interface TempChatNavigationGuardContextValue {
  confirmNavigation: (action: () => void) => void;
}

const TempChatNavigationGuardContext = createContext<TempChatNavigationGuardContextValue | null>(null);

interface DialogContent {
  title: string;
  description: string;
}

const resolveDialogContent = (
  isTempChatVisible: boolean,
  dirty: ComposerDirtyState,
  t: (key: string) => string,
): DialogContent => {
  const hasDraft = dirty.hasText || dirty.hasImages;

  if (isTempChatVisible && hasDraft) {
    return {
      title: t("chat.actions.resetTempChatConfirmTitle"),
      description: t("chat.actions.resetTempChatWithDraftConfirmMessage"),
    };
  }
  if (isTempChatVisible) {
    return {
      title: t("chat.actions.resetTempChatConfirmTitle"),
      description: t("chat.actions.resetTempChatConfirmMessage"),
    };
  }
  return {
    title: t("chat.actions.discardDraftConfirmTitle"),
    description: t("chat.actions.discardDraftConfirmMessage"),
  };
};

export const TempChatNavigationGuardProvider = ({ children }: { children: ReactNode }) => {
  const { t } = useTranslation();
  const { triggerReset } = useTempChatReset();
  const { invokeSaveAction, saveAction } = useTempChatSaveAction();
  const { dirty, discardDraft } = useComposerDirty();

  const needsGuard = saveAction.isVisible || dirty.hasText || dirty.hasImages;
  const leaveGuard = useNavigationLeaveGuard({
    enabled: needsGuard,
    beforeUnload: false,
    priority: 50,
  });

  const confirmNavigation = useCallback(
    (action: () => void) => {
      if (!needsGuard) {
        action();
        return;
      }

      leaveGuard.requestLeave(action);
    },
    [leaveGuard, needsGuard],
  );

  const handleOpenChange = useCallback(
    (open: boolean) => {
      if (!open) {
        leaveGuard.cancelLeave();
      }
    },
    [leaveGuard],
  );

  const handleConfirm = useCallback(() => {
    leaveGuard.confirmLeave(() => {
      if (saveAction.isVisible) {
        triggerReset();
        // draft discard runs via the reset handler registered in ChatComposer
      } else {
        discardDraft();
      }
    });
  }, [discardDraft, leaveGuard, saveAction.isVisible, triggerReset]);

  const handleSave = useCallback(async () => {
    if (saveAction.isDisabled) {
      return;
    }
    const result = await invokeSaveAction();
    if (result.status === "saved") {
      leaveGuard.cancelLeave();
    }
  }, [invokeSaveAction, leaveGuard, saveAction.isDisabled]);

  const value = useMemo(
    () => ({
      confirmNavigation,
    }),
    [confirmNavigation],
  );

  const dialogContent = resolveDialogContent(saveAction.isVisible, dirty, t);
  const confirmLabel = saveAction.isVisible
    ? t("chat.actions.resetTempChatConfirm")
    : t("chat.actions.discardDraftConfirm");

  return (
    <TempChatNavigationGuardContext.Provider value={value}>
      {children}
      <IntentAlertDialog
        state={{
          open: leaveGuard.isLeaveConfirmationOpen,
          onOpenChange: handleOpenChange,
        }}
        content={{
          intent: saveAction.isVisible ? "warning" : "destructive",
          icon: saveAction.isVisible ? TriangleAlert : Trash2,
          title: dialogContent.title,
          description: dialogContent.description,
          cancelLabel: t("common.actions.cancel"),
        }}
        actions={{
          primary: {
            label: confirmLabel,
            variant: "destructive",
            disabled: saveAction.isSaving,
            icon: saveAction.isVisible ? RotateCcw : Trash2,
            onClick: handleConfirm,
          },
          secondary: saveAction.isVisible
            ? {
                label: t("chat.actions.saveToChat"),
                variant: "outline",
                loadingLabel: t("chat.actions.savingTempChat"),
                loading: saveAction.isSaving,
                disabled: saveAction.isDisabled,
                icon: MessageSquare,
                onClick: () => void handleSave(),
              }
            : undefined,
        }}
      />
    </TempChatNavigationGuardContext.Provider>
  );
};

export const useTempChatNavigationGuard = () => {
  const context = useContext(TempChatNavigationGuardContext);
  if (!context) {
    throw new Error("useTempChatNavigationGuard must be used within TempChatNavigationGuardProvider");
  }
  return context;
};
