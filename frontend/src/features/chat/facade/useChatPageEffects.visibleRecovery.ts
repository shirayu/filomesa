import { useEffect, useRef } from "react";
import { CACHE_KEYS } from "@/constants/cache";
import { triggerVisibleChatHistoryReconciliation } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import { closeSessionMutationGate } from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import type { LocalStreamLifecycle } from "@/features/chat/sessions/localStreamLifecycle";
import { cancelReconciliation } from "@/features/chat/sessions/runtimeReconciliationFacade";
import { useOptionalSessionDepartureManager } from "@/features/chat/sessions/sessionDepartureManager";
import { recoverAuthThenRetry } from "@/hooks/api/authRecovery";
import { useAuthRecoveryService } from "@/hooks/auth/authRecoveryContext";
import { useLatestRef } from "@/hooks/useLatestRef";
import { createVisibleRecoveryAuthPauseState } from "./useChatPageEffects.visibleRecovery.auth";
import { createLocalStreamRecoveryDeferral } from "./useChatPageEffects.visibleRecovery.local";
import {
  nextProbeInterval,
  PROBE_CANCELLED,
  PROBE_TIMED_OUT,
  PROBE_TIMEOUT_MS,
  settleVisibleHistoryProbe,
} from "./useChatPageEffects.visibleRecovery.probe";
import type { UseVisibleHistoryRecoveryEffectParams } from "./useChatPageEffects.visibleRecovery.types";

export const useVisibleHistoryRecoveryEffect = ({
  sessionId,
  currentSessionId,
  isTempMode,
  queryClient,
  localStreamLifecycle,
  isStreaming,
  lastAppliedSettlementGenerationRef,
}: UseVisibleHistoryRecoveryEffectParams) => {
  const authRecoveryService = useAuthRecoveryService();
  const departureCommand = useOptionalSessionDepartureManager()?.command;
  const isStreamingRef = useLatestRef(isStreaming);
  const localRecoveryPendingUntilIdleRef = useRef(false);
  const localRecoveryWhenIdleRef = useRef<(() => void) | null>(null);
  const activePersistedSessionId =
    !isTempMode && sessionId !== undefined && sessionId === currentSessionId ? sessionId : undefined;

  useEffect(() => {
    if (activePersistedSessionId === undefined) {
      return;
    }

    let stopped = false;
    const authPauseState = createVisibleRecoveryAuthPauseState(authRecoveryService);
    let previousVisibility = document.visibilityState;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let recoveryFrame: number | null = null;
    let probeController: AbortController | null = null;
    let cancelProbeWait: (() => void) | null = null;
    let workKind: "probe" | "recovery" | null = null;
    let workGeneration = 0;
    let scheduledRecoveryReason: "visible" | "local-stream" = "visible";
    let nextDeadline = Date.now() + nextProbeInterval();

    const canRun = (): boolean => !stopped && !authPauseState.isPaused() && document.visibilityState === "visible";

    const clearTimer = () => {
      if (timer !== null) {
        clearTimeout(timer);
        timer = null;
      }
    };

    const clearRecoveryFrame = () => {
      if (recoveryFrame !== null) {
        window.cancelAnimationFrame(recoveryFrame);
        recoveryFrame = null;
      }
    };

    const cancelCurrentWork = () => {
      workGeneration += 1;
      const cancelledKind = workKind;
      workKind = null;
      probeController?.abort();
      probeController = null;
      cancelProbeWait?.();
      cancelProbeWait = null;
      if (cancelledKind === "recovery") {
        cancelReconciliation(activePersistedSessionId);
        void queryClient.cancelQueries({ queryKey: CACHE_KEYS.CHAT_HISTORY(activePersistedSessionId) });
      }
    };

    const advanceDeadlinePastNow = () => {
      const now = Date.now();
      do {
        nextDeadline += nextProbeInterval();
      } while (nextDeadline <= now);
    };

    const resetDeadline = () => {
      nextDeadline = Date.now() + nextProbeInterval();
    };

    let scheduleProbe: () => void = () => undefined;
    let startRecovery: () => void = () => undefined;
    let scheduleRecovery: (reason?: "visible" | "local-stream") => void = () => undefined;

    const finishWork = (generation: number, options: { resetDeadline?: boolean } = {}) => {
      if (generation !== workGeneration) {
        return;
      }
      workKind = null;
      probeController = null;
      cancelProbeWait = null;
      if (options.resetDeadline) {
        resetDeadline();
      }
      scheduleProbe();
    };

    const closeAndScheduleLocalRecovery = () => {
      closeSessionMutationGate(activePersistedSessionId, {
        reconciliationTriggerReason: "local-stream",
      });
      scheduleRecovery("local-stream");
    };

    const scheduleLocalRecoveryWhenIdle = () => {
      if (isStreamingRef.current) {
        localRecoveryPendingUntilIdleRef.current = true;
        return;
      }
      localRecoveryPendingUntilIdleRef.current = false;
      closeAndScheduleLocalRecovery();
    };

    const localStreamRecoveryDeferral = createLocalStreamRecoveryDeferral({
      lifecycle: localStreamLifecycle,
      sessionId: activePersistedSessionId,
      onReady: scheduleLocalRecoveryWhenIdle,
    });

    const handleLocalUnsettledProbe = (
      generation: number,
      probeSnapshot: ReturnType<LocalStreamLifecycle["snapshot"]>,
    ): boolean => {
      if (!localStreamRecoveryDeferral.handleProbe(probeSnapshot)) return false;
      finishWork(generation);
      return true;
    };

    const startProbe = () => {
      if (!canRun() || workKind !== null) {
        return;
      }
      workKind = "probe";
      const generation = ++workGeneration;
      const probeSnapshot = localStreamLifecycle.snapshot(activePersistedSessionId);
      const controller = new AbortController();
      probeController = controller;
      let timeoutHandle: ReturnType<typeof setTimeout> | null = null;
      const cancelled = new Promise<typeof PROBE_CANCELLED>((resolve) => {
        cancelProbeWait = () => resolve(PROBE_CANCELLED);
      });
      const timedOut = new Promise<typeof PROBE_TIMED_OUT>((resolve) => {
        // lint: timer-lifecycle-exempt - cleared when the probe settles and by the effect cleanup
        timeoutHandle = setTimeout(() => {
          controller.abort();
          resolve(PROBE_TIMED_OUT);
        }, PROBE_TIMEOUT_MS);
      });
      const request = recoverAuthThenRetry(
        authRecoveryService,
        queryClient,
        () => chatSessionService.probeRuntimeHistory(activePersistedSessionId, controller.signal),
        { mode: "authenticated-only" },
      ).then(
        (value) => ({ kind: "value" as const, value }),
        (error: unknown) => ({ kind: "error" as const, error }),
      );

      void Promise.race([request, timedOut, cancelled]).then((outcome) => {
        if (timeoutHandle !== null) {
          clearTimeout(timeoutHandle);
        }
        return settleVisibleHistoryProbe({
          outcome,
          generation,
          currentGeneration: workGeneration,
          probeSnapshot,
          sessionId: activePersistedSessionId,
          authRecoveryService,
          departureCommand,
          lastAppliedSettlementGenerationRef,
          onLocalUnsettledProbe: handleLocalUnsettledProbe,
          onFinish: finishWork,
        });
      });
    };

    scheduleProbe = () => {
      clearTimer();
      if (!canRun() || workKind !== null) {
        return;
      }
      const delay = Math.max(0, nextDeadline - Date.now());
      // lint: timer-lifecycle-exempt - re-armed from the effect's probe loop and cleared by the effect cleanup (clearTimer)
      timer = setTimeout(() => {
        timer = null;
        if (!canRun() || workKind !== null) {
          return;
        }
        advanceDeadlinePastNow();
        startProbe();
      }, delay);
    };

    startRecovery = () => {
      recoveryFrame = null;
      if (!canRun() || workKind !== null) {
        return;
      }
      workKind = "recovery";
      const generation = ++workGeneration;
      const reason = scheduledRecoveryReason;
      scheduledRecoveryReason = "visible";
      const recovery = triggerVisibleChatHistoryReconciliation(queryClient, activePersistedSessionId, reason);
      void recovery.then(
        () => finishWork(generation, { resetDeadline: true }),
        () => finishWork(generation, { resetDeadline: true }),
      );
    };

    scheduleRecovery = (reason = "visible") => {
      if (!canRun() || recoveryFrame !== null || workKind === "recovery") {
        return;
      }
      scheduledRecoveryReason = reason;
      clearTimer();
      if (workKind === "probe") {
        cancelCurrentWork();
      }
      recoveryFrame = window.requestAnimationFrame(startRecovery);
    };

    const pause = () => {
      clearTimer();
      clearRecoveryFrame();
      localStreamRecoveryDeferral.clear();
      localRecoveryPendingUntilIdleRef.current = false;
      cancelCurrentWork();
    };

    const handleVisibilityChange = () => {
      const nextVisibility = document.visibilityState;
      const returnedFromHidden = previousVisibility === "hidden" && nextVisibility === "visible";
      previousVisibility = nextVisibility;
      if (nextVisibility !== "visible") {
        pause();
        return;
      }
      if (returnedFromHidden) {
        scheduleRecovery();
      }
    };

    // lint: singleton-effect-owner - chat page effects own the auth pause subscription for visible recovery
    const unsubscribeAuthPause = authPauseState.subscribe({ pause, resume: () => scheduleRecovery() });
    const handleFocus = () => scheduleRecovery();

    localRecoveryWhenIdleRef.current = () => {
      scheduleLocalRecoveryWhenIdle();
    };

    // lint: singleton-effect-owner - chat page effects own visible recovery for the active persisted session
    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("focus", handleFocus);
    scheduleProbe();

    return () => {
      stopped = true;
      unsubscribeAuthPause();
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("focus", handleFocus);
      clearTimer();
      clearRecoveryFrame();
      localStreamRecoveryDeferral.clear();
      localRecoveryWhenIdleRef.current = null;
      cancelCurrentWork();
    };
  }, [
    activePersistedSessionId,
    authRecoveryService,
    departureCommand,
    lastAppliedSettlementGenerationRef,
    localStreamLifecycle,
    queryClient,
  ]);

  useEffect(() => {
    if (!isStreaming && localRecoveryPendingUntilIdleRef.current) {
      localRecoveryWhenIdleRef.current?.();
    }
  }, [isStreaming]);
};
