import { useCallback } from "react";
import { useNavigationLeaveGuard } from "@/hooks/useNavigationLeaveGuard";

interface UseUnsavedSettingGuardOptions {
  isDirty: boolean;
  onDiscard: () => void;
}

/**
 * Single entry point for discarding unsaved setting edits. The toolbar
 * Discard button and in-app link navigation both route through
 * `requestDiscard` so exactly one confirmation UI (the caller-rendered
 * dialog) can ever be shown, instead of each call site growing its own
 * bespoke confirmation.
 */
export const useUnsavedSettingGuard = ({ isDirty, onDiscard }: UseUnsavedSettingGuardOptions) => {
  const leaveGuard = useNavigationLeaveGuard({ enabled: isDirty, beforeUnload: true, priority: 100 });

  const requestDiscard = useCallback(() => {
    if (!isDirty) {
      onDiscard();
      return;
    }
    leaveGuard.requestLeave();
  }, [isDirty, leaveGuard, onDiscard]);

  const confirmDiscard = useCallback(() => {
    leaveGuard.confirmLeave(onDiscard);
  }, [leaveGuard, onDiscard]);

  return {
    discardDialogOpen: leaveGuard.isLeaveConfirmationOpen,
    requestDiscard,
    confirmDiscard,
    cancelDiscard: leaveGuard.cancelLeave,
  };
};
