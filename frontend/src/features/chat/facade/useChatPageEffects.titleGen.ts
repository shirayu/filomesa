import { useEffect, useRef } from "react";
import type { UserSettingResponse } from "@/types/api/types.gen";
import type { SessionId } from "@/types/semantic-types.gen";

interface UseTitleGenerationEffectParams {
  sessionId: SessionId | undefined;
  isLoading: boolean;
  isTempMode: boolean;
  allMessagesLength: number;
  setting: UserSettingResponse;
  triggerTempSession: () => void;
}

export const useTitleGenerationEffect = ({
  sessionId,
  isLoading,
  isTempMode,
  allMessagesLength,
  setting,
  triggerTempSession,
}: UseTitleGenerationEffectParams) => {
  const prevSessionIdForTempRef = useRef<SessionId | undefined>(sessionId);

  useEffect(() => {
    if (isTempMode && prevSessionIdForTempRef.current !== undefined) {
      prevSessionIdForTempRef.current = undefined;
      return;
    }

    if (!isTempMode) {
      prevSessionIdForTempRef.current = sessionId;
      return;
    }

    if (
      !setting.settings?.chat?.title_generation?.auto_title_generation_enabled ||
      isLoading ||
      allMessagesLength < 2
    ) {
      return;
    }
    triggerTempSession();
  }, [
    isTempMode,
    sessionId,
    isLoading,
    allMessagesLength,
    setting.settings?.chat?.title_generation?.auto_title_generation_enabled,
    triggerTempSession,
  ]);
};
