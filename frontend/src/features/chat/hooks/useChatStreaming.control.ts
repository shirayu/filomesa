import type { AutomationStreamController } from "@/features/chat/automation/streamControl";

export interface PauseState {
  paused: boolean;
  waiters: Array<() => void>;
}

export const createPauseState = (): PauseState => ({
  paused: false,
  waiters: [],
});

export const createAutomationStreamController = (pauseState: PauseState): AutomationStreamController => {
  return {
    pause: () => {
      pauseState.paused = true;
    },
    resume: () => {
      if (!pauseState.paused) {
        return;
      }
      pauseState.paused = false;
      const waiters = [...pauseState.waiters];
      pauseState.waiters = [];
      for (const waiter of waiters) {
        waiter();
      }
    },
    isPaused: () => pauseState.paused,
  };
};

export const waitWhilePaused = async (pauseState: PauseState, abortSignal: AbortSignal): Promise<void> => {
  while (pauseState.paused && !abortSignal.aborted) {
    await new Promise<void>((resolve) => {
      pauseState.waiters.push(resolve);
    });
  }
};

export const resetPauseState = (pauseState: PauseState): void => {
  pauseState.paused = false;
  const waiters = [...pauseState.waiters];
  pauseState.waiters = [];
  for (const waiter of waiters) {
    waiter();
  }
};
