import { useCallback, useSyncExternalStore } from "react";
import type { SessionId } from "@/types/semantic-types.gen";
import {
  getSessionMutationAvailabilitySnapshot,
  SESSION_MUTATION_AVAILABILITY,
  type SessionMutationAvailability,
  subscribeSessionMutationAvailability,
} from "./chatSaveCoordinator";

export const useSessionMutationAvailability = (sessionId?: SessionId): SessionMutationAvailability => {
  const subscribe = useCallback(
    (listener: () => void) => (sessionId ? subscribeSessionMutationAvailability(sessionId, listener) : () => {}),
    [sessionId],
  );
  const getSnapshot = useCallback(() => getSessionMutationAvailabilitySnapshot(sessionId), [sessionId]);

  return useSyncExternalStore(subscribe, getSnapshot, () => SESSION_MUTATION_AVAILABILITY.AVAILABLE);
};
