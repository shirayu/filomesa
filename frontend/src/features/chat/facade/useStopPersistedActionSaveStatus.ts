import { useCallback } from "react";
import type { ChatSaveStatusController } from "./chatSaveStatus";
import { applyPersistedActionOutcomeToSaveStatus } from "./persistedActionSaveStatus";

export const useStopSaveStatus = (
  isTempMode: boolean,
  currentSessionId: Parameters<typeof applyPersistedActionOutcomeToSaveStatus>[0]["currentSessionId"],
  saveStatusController: ChatSaveStatusController,
) =>
  useCallback(
    (outcome: Parameters<typeof applyPersistedActionOutcomeToSaveStatus>[0]["outcome"]) =>
      applyPersistedActionOutcomeToSaveStatus({
        outcome,
        isTempMode,
        currentSessionId,
        saveStatusController,
      }),
    [currentSessionId, isTempMode, saveStatusController],
  );
