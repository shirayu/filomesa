import type { AuthRecoveryService } from "@/hooks/auth/authRecoveryService";

interface AuthPauseCallbacks {
  pause: () => void;
  resume: () => void;
}

export const createVisibleRecoveryAuthPauseState = (authRecoveryService: AuthRecoveryService) => {
  let authRequiredPaused = authRecoveryService.getAuthRequiredSnapshot() !== null;
  let authGenerationPaused = false;

  return {
    isPaused: (): boolean => authRequiredPaused || authGenerationPaused,
    subscribe: ({ pause, resume }: AuthPauseCallbacks): (() => void) => {
      // lint: singleton-effect-owner - mounted chat PageEffects own the returned auth generation cleanup
      const unsubscribeGeneration = authRecoveryService.subscribeAuthSessionGeneration(() => {
        authGenerationPaused = true;
        pause();
      });
      // lint: singleton-effect-owner - mounted chat PageEffects own the returned auth marker cleanup
      const unsubscribeRequiredMarker = authRecoveryService.subscribeAuthRequiredMarker(() => {
        authRequiredPaused = authRecoveryService.getAuthRequiredSnapshot() !== null;
        if (authRequiredPaused) {
          pause();
          return;
        }
        authGenerationPaused = false;
        resume();
      });
      return () => {
        unsubscribeGeneration();
        unsubscribeRequiredMarker();
      };
    },
  };
};
