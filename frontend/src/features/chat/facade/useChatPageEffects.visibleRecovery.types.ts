import type { QueryClient } from "@tanstack/react-query";
import type { LocalStreamLifecycle } from "@/features/chat/sessions/localStreamLifecycle";
import type { SessionId, SettlementGeneration } from "@/types/semantic-types.gen";

export interface UseVisibleHistoryRecoveryEffectParams {
  sessionId: SessionId | undefined;
  currentSessionId: SessionId | undefined;
  isTempMode: boolean;
  queryClient: QueryClient;
  localStreamLifecycle: LocalStreamLifecycle;
  isStreaming: boolean;
  lastAppliedSettlementGenerationRef?: React.RefObject<SettlementGeneration | null>;
}
