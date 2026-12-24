import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  type ReactNode,
  startTransition,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useTranslation } from "react-i18next";
import { SECOND_TICK_INTERVAL_MS } from "@/constants/ui";
import { useLatestRef } from "@/hooks/useLatestRef";
import { useOptionalNotificationActions } from "@/hooks/useNotifications";
import { formatElapsed } from "@/lib/durationFormat";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import type { DurationMilliseconds, WireModelId } from "@/types/semantic-types.gen";
import {
  advanceElapsedAnchors,
  anchorElapsedMs,
  type ElapsedAnchors,
  EMPTY_ELAPSED_ANCHORS,
} from "./loadingElapsedAnchors";
import { subscribeRunningModels } from "./runningModelsClient";
import { areLoadingModelsEqual, areSetsEqual, EMPTY_LOADING_MODELS, type LoadingModels } from "./runningModelsFrame";
import { refreshModelsCatalog } from "./runningModelsStream";

interface RunningModelsContextValue {
  runningModels: Set<WireModelId>;
  loadingModels: LoadingModels;
  /** Local models whose upstream inference is paused; empty when not paused or unknown. */
  pausedModels: ReadonlySet<WireModelId>;
  /** Observed startup elapsed ms for a loading model, or null when it is not loading. Reads a ref; not reactive. */
  readLoadingElapsedMs: (modelId: WireModelId) => number | null;
}

type RuntimeProjection = Pick<RunningModelsContextValue, "runningModels" | "loadingModels" | "pausedModels">;

const nowMs = () => performance.now();

const EMPTY_PAUSED_MODELS: ReadonlySet<WireModelId> = new Set();

const EMPTY_PROJECTION: RuntimeProjection = {
  runningModels: new Set(),
  loadingModels: EMPTY_LOADING_MODELS,
  pausedModels: EMPTY_PAUSED_MODELS,
};

const RunningModelsContext = createContext<RunningModelsContextValue | null>(null);

export const RunningModelsProvider = ({ children }: { children: ReactNode }) => {
  const queryClient = useQueryClient();
  const [projection, setProjection] = useState<RuntimeProjection>(EMPTY_PROJECTION);
  const { t } = useTranslation();
  const notifyActions = useOptionalNotificationActions();
  // Anchors live in a ref: they advance every frame but must not re-render consumers (they tick on their own).
  const anchorsRef = useRef<ElapsedAnchors>(EMPTY_ELAPSED_ANCHORS);
  const readyNotifierRef = useLatestRef<(modelId: WireModelId, durationMs: DurationMilliseconds) => void>(
    (modelId, durationMs) => {
      notifyActions?.notify({
        kind: "user-message",
        level: "success",
        source: "system",
        message: t("chat.models.startupReady", {
          model: modelId,
          time: formatElapsed(durationMs),
        }),
      });
    },
  );

  useEffect(() => {
    let disposed = false;
    // Bumped on unsupported/cleanup so a transition queued before it cannot overwrite the newer projection.
    let projectionGeneration = 0;
    let wakeQueued = false;

    const publishModels = (generation: number, next: RuntimeProjection) => {
      startTransition(() => {
        setProjection((previous) => {
          if (disposed || generation !== projectionGeneration) return previous;
          // Ready, loading, and paused are one snapshot: progress/message change even when ready IDs are equal.
          return areSetsEqual(previous.runningModels, next.runningModels) &&
            areSetsEqual(previous.pausedModels, next.pausedModels) &&
            areLoadingModelsEqual(previous.loadingModels, next.loadingModels)
            ? previous
            : next;
        });
      });
    };

    // The shared worker (or, degraded, this tab) owns the connection; frames are handled here once per tab.
    // lint: singleton-effect-exempt - RunningModelsProvider owns the running-models connection lifecycle.
    const connection = subscribeRunningModels({
      onFrame: (frame) => {
        if (disposed) return;
        // Transition detection runs here, once per frame, so StrictMode-replayed state updaters never notify.
        const { anchors, completed } = advanceElapsedAnchors(anchorsRef.current, frame, nowMs());
        anchorsRef.current = anchors;
        for (const { modelId, durationMs } of completed) readyNotifierRef.current(modelId, durationMs);
        publishModels(projectionGeneration, {
          runningModels: frame.runningModels,
          loadingModels: frame.loadingModels,
          pausedModels: frame.pausedModels,
        });
        if (frame.catalogRefreshRequired) {
          void refreshModelsCatalog(queryClient, () => !disposed);
        }
      },
      onUnsupported: () => {
        if (disposed) return;
        projectionGeneration += 1;
        anchorsRef.current = EMPTY_ELAPSED_ANCHORS;
        setProjection(EMPTY_PROJECTION);
      },
    });

    const wake = () => {
      if (disposed || document.visibilityState !== "visible") return;
      if (wakeQueued) return;
      wakeQueued = true;
      queueMicrotask(() => {
        wakeQueued = false;
        if (!disposed) connection.wake();
      });
    };

    const unsubscribe = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.SETTINGS_CHANGED, wake);
    // lint: singleton-effect-exempt - RunningModelsProvider owns its visibility wakeup lifecycle.
    document.addEventListener("visibilitychange", wake);
    // lint: singleton-effect-exempt - RunningModelsProvider owns its focus wakeup lifecycle.
    window.addEventListener("focus", wake);

    return () => {
      disposed = true;
      projectionGeneration += 1;
      unsubscribe();
      document.removeEventListener("visibilitychange", wake);
      window.removeEventListener("focus", wake);
      connection.close();
    };
  }, [queryClient, readyNotifierRef]);

  const readLoadingElapsedMs = useCallback((modelId: WireModelId): number | null => {
    const anchor = anchorsRef.current.get(modelId);
    return anchor === undefined ? null : anchorElapsedMs(anchor, nowMs());
  }, []);

  const value = useMemo(() => ({ ...projection, readLoadingElapsedMs }), [projection, readLoadingElapsedMs]);

  return <RunningModelsContext.Provider value={value}>{children}</RunningModelsContext.Provider>;
};

export const useRunningModels = () => {
  const context = useContext(RunningModelsContext);
  if (context === null) {
    throw new Error("useRunningModels must be used within RunningModelsProvider");
  }
  return context;
};

/** Startup detail for models that are starting; empty outside the Provider so selectors render without it. */
export const useLoadingModels = (): LoadingModels =>
  useContext(RunningModelsContext)?.loadingModels ?? EMPTY_LOADING_MODELS;

/** Local models whose upstream inference is paused; empty outside the Provider so selectors render without it. */
export const usePausedModels = (): ReadonlySet<WireModelId> =>
  useContext(RunningModelsContext)?.pausedModels ?? EMPTY_PAUSED_MODELS;

/** Observed startup elapsed ms for `modelId`, re-read every second while it is loading; null otherwise. */
export const useLoadingElapsedMs = (modelId: WireModelId): number | null => {
  const context = useContext(RunningModelsContext);
  const [, setTick] = useState(0);
  const isLoading = context?.loadingModels.has(modelId) === true;
  useEffect(() => {
    if (!isLoading) return;
    // lint: singleton-effect-exempt - component-local display tick for the mounted startup panel, not app-global state
    const timer = setInterval(() => setTick((tick) => tick + 1), SECOND_TICK_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [isLoading]);
  return isLoading ? (context?.readLoadingElapsedMs(modelId) ?? null) : null;
};
