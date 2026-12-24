import { type Dispatch, type MutableRefObject, type SetStateAction, useEffect } from "react";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import type { Message } from "@/types/chat";
import type { SessionId } from "@/types/semantic-types.gen";
import type { PendingSavedTitleIntent } from "./useAutoChatTitleGeneration.saved";

export const useAutoChatTitleGenerationLifecycle = ({
  sessionId,
  sessionTitle,
  isTempMode,
  tempTitle,
  hasGeneratedSavedRef,
  pendingSavedTitleIntentRef,
  savedSessionRef,
  hasGeneratedTempRef,
  setIsGeneratingTempTitle,
}: {
  sessionId?: SessionId;
  sessionTitle?: string | null;
  isTempMode: boolean;
  tempTitle: string | null;
  hasGeneratedSavedRef: MutableRefObject<boolean>;
  pendingSavedTitleIntentRef: MutableRefObject<PendingSavedTitleIntent | null>;
  savedSessionRef: MutableRefObject<SessionId | undefined>;
  hasGeneratedTempRef: MutableRefObject<boolean>;
  setIsGeneratingTempTitle: Dispatch<SetStateAction<boolean>>;
}): void => {
  useEffect(() => {
    if (sessionId !== savedSessionRef.current) {
      savedSessionRef.current = sessionId;
      hasGeneratedSavedRef.current = false;
      pendingSavedTitleIntentRef.current = null;
    }
  }, [sessionId, hasGeneratedSavedRef, pendingSavedTitleIntentRef, savedSessionRef]);

  useEffect(() => {
    if (sessionTitle) pendingSavedTitleIntentRef.current = null;
  }, [sessionTitle, pendingSavedTitleIntentRef]);

  useEffect(
    () => () => {
      pendingSavedTitleIntentRef.current = null;
    },
    [pendingSavedTitleIntentRef],
  );

  useAdjustStateOnChange(isTempMode, () => {
    if (!isTempMode) setIsGeneratingTempTitle(false);
  });
  useEffect(() => {
    if (!isTempMode) {
      hasGeneratedTempRef.current = false;
    }
  }, [isTempMode, hasGeneratedTempRef]);

  useEffect(() => {
    if (tempTitle !== null) hasGeneratedTempRef.current = true;
  }, [tempTitle, hasGeneratedTempRef]);
};

export const usePendingSavedTitleRetry = ({
  pendingSavedTitleIntentRef,
  isTempMode,
  sessionId,
  sessionTitle,
  isLoading,
  hasTitleModel,
  isEnabled,
  triggerSavedSession,
}: {
  pendingSavedTitleIntentRef: MutableRefObject<PendingSavedTitleIntent | null>;
  isTempMode: boolean;
  sessionId?: SessionId;
  sessionTitle?: string | null;
  isLoading: boolean;
  hasTitleModel: boolean;
  isEnabled: boolean;
  triggerSavedSession: (sessionId?: SessionId | null, messages?: Message[]) => Promise<void>;
}): void => {
  useEffect(() => {
    const pendingIntent = pendingSavedTitleIntentRef.current;
    if (!pendingIntent) return;
    if (isTempMode || sessionId !== pendingIntent.sessionId || !isEnabled || sessionTitle) {
      pendingSavedTitleIntentRef.current = null;
      return;
    }
    if (isLoading || !hasTitleModel) return;
    pendingSavedTitleIntentRef.current = null;
    void triggerSavedSession(pendingIntent.sessionId, pendingIntent.messages);
  }, [
    pendingSavedTitleIntentRef,
    isLoading,
    isTempMode,
    isEnabled,
    hasTitleModel,
    sessionId,
    sessionTitle,
    triggerSavedSession,
  ]);
};
