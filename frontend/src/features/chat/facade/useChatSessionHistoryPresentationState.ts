import { useMemo, useRef, useState } from "react";
import type { ChatSessionChangedMutation } from "@/services/crossTabEvents";
import type { SessionId, SettlementGeneration } from "@/types/semantic-types.gen";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import type { SessionHistorySyncMarkChangeHandler } from "./useChatPageEffects.sessionHistory.syncMark";

export const useChatSessionHistoryPresentationState = () => {
  const lastAppliedSettlementGenerationRef = useRef<SettlementGeneration | null>(null);
  const justFinishedAwaitingReconciliationRef = useRef(false);
  const lastSyncedSessionKeyRef = useRef<SessionHistorySyncMark | null>(null);
  const [appliedSyncMark, setAppliedSyncMark] = useState<SessionHistorySyncMark | null>(null);
  const onSessionHistorySyncMarkChange: SessionHistorySyncMarkChangeHandler = setAppliedSyncMark;
  const crossTabSessionChangeHintsRef = useRef(new Map<SessionId, ChatSessionChangedMutation>());

  return useMemo(
    () => ({
      appliedSyncMark,
      crossTabSessionChangeHintsRef,
      justFinishedAwaitingReconciliationRef,
      lastAppliedSettlementGenerationRef,
      lastSyncedSessionKeyRef,
      onSessionHistorySyncMarkChange,
    }),
    [appliedSyncMark],
  );
};
