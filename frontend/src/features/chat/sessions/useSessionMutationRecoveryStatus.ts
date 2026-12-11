import { useCallback, useSyncExternalStore } from "react";
import type { SessionId } from "@/types/semantic-types.gen";
import {
  getSessionMutationRecoverySnapshot,
  type RecoveryPresentationSnapshot,
  subscribeSessionMutationRecovery,
} from "./runtimeReconciliationFacade";

export const useSessionMutationRecoveryStatus = (sessionId?: SessionId): RecoveryPresentationSnapshot | null => {
  const subscribe = useCallback(
    (listener: () => void) => (sessionId ? subscribeSessionMutationRecovery(sessionId, listener) : () => {}),
    [sessionId],
  );
  const getSnapshot = useCallback(() => getSessionMutationRecoverySnapshot(sessionId), [sessionId]);

  return useSyncExternalStore(subscribe, getSnapshot, () => null);
};
