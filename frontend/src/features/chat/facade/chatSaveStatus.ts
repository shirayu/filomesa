import { useCallback, useEffect, useMemo, useRef, useState } from "react";

export type ChatSaveStatus = "idle" | "saving" | "saved" | "error" | "offline" | "unsaved";

export interface ChatSaveStatusController {
  savingState: ChatSaveStatus;
  markSaving: () => void;
  markSaved: () => void;
  markUnsaved: () => void;
  markError: () => void;
  markOffline: () => void;
  resetForBoundaryChange: () => void;
}

export const useChatSaveStatusController = (resetDelayMs = 2000): ChatSaveStatusController => {
  const [savingState, setSavingState] = useState<ChatSaveStatus>("idle");
  const generationRef = useRef(0);
  const savedResetTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearSavedResetTimer = useCallback(() => {
    if (!savedResetTimerRef.current) {
      return;
    }
    clearTimeout(savedResetTimerRef.current);
    savedResetTimerRef.current = null;
  }, []);

  const advanceTo = useCallback(
    (status: ChatSaveStatus) => {
      clearSavedResetTimer();
      generationRef.current += 1;
      setSavingState(status);
    },
    [clearSavedResetTimer],
  );

  const markSaved = useCallback(() => {
    clearSavedResetTimer();
    generationRef.current += 1;
    const generation = generationRef.current;
    setSavingState("saved");
    savedResetTimerRef.current = setTimeout(() => {
      savedResetTimerRef.current = null;
      setSavingState((current) => {
        if (generationRef.current !== generation || current !== "saved") {
          return current;
        }
        return "idle";
      });
    }, resetDelayMs);
  }, [clearSavedResetTimer, resetDelayMs]);

  useEffect(() => clearSavedResetTimer, [clearSavedResetTimer]);

  const resetForBoundaryChange = useCallback(() => advanceTo("idle"), [advanceTo]);

  const markSaving = useCallback(() => advanceTo("saving"), [advanceTo]);
  const markUnsaved = useCallback(() => advanceTo("unsaved"), [advanceTo]);
  const markError = useCallback(() => advanceTo("error"), [advanceTo]);
  const markOffline = useCallback(() => advanceTo("offline"), [advanceTo]);

  return useMemo(
    () => ({
      savingState,
      markSaving,
      markSaved,
      markUnsaved,
      markError,
      markOffline,
      resetForBoundaryChange,
    }),
    [markError, markOffline, markSaved, markSaving, markUnsaved, resetForBoundaryChange, savingState],
  );
};
