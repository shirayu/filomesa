import { type Dispatch, type MutableRefObject, type SetStateAction, useCallback, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { PendingSavedTitleIntent } from "./useAutoChatTitleGeneration.saved";

export interface AutoTitleRun {
  signal: AbortSignal;
  /** Clears progress unless Stop already ended this run. */
  finish: () => void;
}

/**
 * Runs one automatic title generation. After Stop the result is discarded and failures are not
 * reported, because the abort was requested by the user rather than caused by a fault.
 */
export const runAutoTitle = async <T>(
  run: AutoTitleRun,
  execute: (signal: AbortSignal) => Promise<T>,
  handlers: { onResult: (result: T) => void; onError: (error: unknown) => void },
): Promise<void> => {
  try {
    const result = await execute(run.signal);
    if (!run.signal.aborted) handlers.onResult(result);
  } catch (error) {
    if (!run.signal.aborted) handlers.onError(error);
  } finally {
    run.finish();
  }
};

/**
 * Owns the AbortController of each automatic title run and the Stop transition.
 * Stop is a client-side abort: it ends progress at once, never re-arms an automatic run,
 * and leaves cleanup (model start, lease release) to the run's own `finally`.
 */
export const useAutoTitleRunControl = ({
  hasGeneratedTempRef,
  isGeneratingTempTitleRef,
  pendingSavedTitleIntentRef,
  setIsGeneratingTempTitle,
}: {
  hasGeneratedTempRef: MutableRefObject<boolean>;
  isGeneratingTempTitleRef: MutableRefObject<boolean>;
  pendingSavedTitleIntentRef: MutableRefObject<PendingSavedTitleIntent | null>;
  setIsGeneratingTempTitle: Dispatch<SetStateAction<boolean>>;
}) => {
  const [isGeneratingSavedTitle, setIsGeneratingSavedTitle] = useState(false);
  const savedControllerRef = useRef<AbortController | null>(null);
  const tempControllerRef = useRef<AbortController | null>(null);

  const beginSaved = useCallback((): AutoTitleRun => {
    const controller = new AbortController();
    savedControllerRef.current = controller;
    setIsGeneratingSavedTitle(true);
    return {
      signal: controller.signal,
      finish: () => {
        if (savedControllerRef.current !== controller) return;
        savedControllerRef.current = null;
        setIsGeneratingSavedTitle(false);
      },
    };
  }, []);

  const beginTemp = useCallback((): AutoTitleRun => {
    const controller = new AbortController();
    tempControllerRef.current = controller;
    isGeneratingTempTitleRef.current = true;
    setIsGeneratingTempTitle(true);
    return {
      signal: controller.signal,
      finish: () => {
        if (tempControllerRef.current !== controller) return;
        tempControllerRef.current = null;
        isGeneratingTempTitleRef.current = false;
        setIsGeneratingTempTitle(false);
      },
    };
  }, [isGeneratingTempTitleRef, setIsGeneratingTempTitle]);

  const stop = useCallback(() => {
    const savedController = savedControllerRef.current;
    if (savedController) {
      savedControllerRef.current = null;
      // hasGeneratedSavedRef stays true so Stop never re-triggers the automatic run.
      pendingSavedTitleIntentRef.current = null;
      savedController.abort();
      setIsGeneratingSavedTitle(false);
    }
    const tempController = tempControllerRef.current;
    if (tempController) {
      tempControllerRef.current = null;
      hasGeneratedTempRef.current = true;
      isGeneratingTempTitleRef.current = false;
      tempController.abort();
      setIsGeneratingTempTitle(false);
    }
  }, [hasGeneratedTempRef, isGeneratingTempTitleRef, pendingSavedTitleIntentRef, setIsGeneratingTempTitle]);

  return { isGeneratingSavedTitle, beginSaved, beginTemp, stop };
};

/** Reporter with a stable identity so error reporting never changes callback dependencies. */
export const useStableTitleErrorReporter = () => {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("chat");
  const tRef = useLatestRef(t);
  const handleErrorRef = useLatestRef(handleError);
  return useCallback(
    (error: unknown) => {
      handleErrorRef.current(error, tRef.current("chat.sessions.titleGenerateError"), undefined, "client-coded");
    },
    [handleErrorRef, tRef],
  );
};
