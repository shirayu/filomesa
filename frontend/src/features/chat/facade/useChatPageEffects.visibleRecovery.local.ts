import {
  hasLocalStreamActivitySince,
  type LocalStreamLifecycle,
  type LocalStreamLifecycleSnapshot,
} from "@/features/chat/sessions/localStreamLifecycle";
import type { SessionId } from "@/types/semantic-types.gen";

interface LocalStreamRecoveryDeferralParams {
  lifecycle: LocalStreamLifecycle;
  sessionId: SessionId;
  onReady: () => void;
}

export interface LocalStreamRecoveryDeferral {
  handleProbe(snapshot: LocalStreamLifecycleSnapshot): boolean;
  clear(): void;
}

export const createLocalStreamRecoveryDeferral = ({
  lifecycle,
  sessionId,
  onReady,
}: LocalStreamRecoveryDeferralParams): LocalStreamRecoveryDeferral => {
  let unsubscribe: (() => void) | null = null;

  const clear = () => {
    unsubscribe?.();
    unsubscribe = null;
  };

  const waitForTerminal = () => {
    if (lifecycle.snapshot(sessionId).activeEpisodeCount === 0) {
      onReady();
      return;
    }
    clear();
    unsubscribe = lifecycle.subscribe(sessionId, (snapshot) => {
      if (snapshot.activeEpisodeCount > 0) return;
      clear();
      onReady();
    });
  };

  return {
    handleProbe(snapshot) {
      const current = lifecycle.snapshot(sessionId);
      if (current.activeEpisodeCount > 0) {
        waitForTerminal();
        return true;
      }
      if (!hasLocalStreamActivitySince(snapshot, current)) return false;
      onReady();
      return true;
    },
    clear,
  };
};
