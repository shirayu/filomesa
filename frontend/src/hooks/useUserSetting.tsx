import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { CHAT_MODEL_VIEW_SAVE_DEBOUNCE_MS } from "@/constants/ui";
import { useLatestRef } from "@/hooks/useLatestRef";
import { useNotificationActions } from "@/hooks/useNotifications";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import type { UserSettingResponse } from "@/types/api/types.gen";
import { type ChatModelViewPatch, fromApiChatModelView, toApiChatModelView } from "@/utils/modelMeta";
import { loadUserSettingSnapshot } from "./userSettingQuery";
import { DEFAULT_SETTING, mapSettingResponse, type UserSetting } from "./userSettingState";
import {
  applyChatModelViewSaveFailure,
  applyChatModelViewSaveSuccess,
  applyQueuedChatModelViewPatches,
  type ChatModelViewSave,
  type ChatModelViewSaveFailure,
  type ChatModelViewSaveState,
  hasActiveChatModelViewSave,
} from "./useUserSettingChatModelViewQueue";

export type { UserSetting } from "./userSettingState";

interface UserSettingContextType {
  setting: UserSetting;
  syncSetting: (setting: UserSettingResponse) => void;
  reloadSetting: () => Promise<void>;
  enqueueChatModelViewPatch: (
    patch: ChatModelViewPatch,
    save: ChatModelViewSave,
    onError: ChatModelViewSaveFailure,
  ) => void;
  isLoading: boolean;
}

const UserSettingContext = createContext<UserSettingContextType | undefined>(undefined);
const SETTING_BOOTSTRAP_FALLBACK_DEDUPE_KEY = ["user", "setting", "bootstrap", "fallback"].join("-");

export function UserSettingProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const { t } = useTranslation();
  const { notify } = useNotificationActions();
  const notifyRef = useRef(notify);
  const tRef = useRef(t);
  const bootstrapFallbackNotifiedRef = useRef(false);
  const reloadGenerationRef = useRef(0);
  const resumeReloadRef = useRef<Promise<void> | null>(null);
  // Guards setSetting in applyChatModelViewSaveSuccess/Failure below. A
  // per-effect `let ignore = false` doesn't fit: saves are chained through
  // saveState.saveChain across possibly many enqueueChatModelViewPatch calls,
  // so there's no single effect run to scope the flag to. See
  // check-mounted-ref-reset for the lint that keeps this reset on remount.
  const mountedRef = useRef(true);
  const chatModelViewSaveStateRef = useRef<ChatModelViewSaveState>({
    acknowledgedSettings: fromApiChatModelView(DEFAULT_SETTING.settings.chat.chat_model_view),
    pendingPatches: [],
    inFlightBatches: [],
    saveTimer: null,
    saveChain: Promise.resolve(),
    externalSnapshotPending: false,
  });
  const [setting, setSetting] = useState<UserSetting>(DEFAULT_SETTING);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    notifyRef.current = notify;
    tRef.current = t;
  }, [notify, t]);

  const syncSetting = useCallback(
    (nextSetting: UserSettingResponse) => {
      reloadGenerationRef.current += 1;
      void queryClient.cancelQueries({ queryKey: CACHE_KEYS.USER_SETTINGS });
      queryClient.setQueryData(CACHE_KEYS.USER_SETTINGS, nextSetting);
      const mappedSetting = mapSettingResponse(nextSetting);
      const saveState = chatModelViewSaveStateRef.current;

      if (hasActiveChatModelViewSave(saveState)) {
        saveState.externalSnapshotPending = true;
        setSetting((current) => ({
          ...mappedSetting,
          settings: {
            ...mappedSetting.settings,
            chat: { ...mappedSetting.settings.chat, chat_model_view: current.settings.chat.chat_model_view },
          },
        }));
        return;
      }

      saveState.acknowledgedSettings = fromApiChatModelView(mappedSetting.settings.chat.chat_model_view);
      setSetting(mappedSetting);
    },
    [queryClient],
  );

  const loadSetting = useCallback(async () => {
    const reloadGeneration = ++reloadGenerationRef.current;
    try {
      const responseData = await loadUserSettingSnapshot(queryClient);

      if (reloadGeneration !== reloadGenerationRef.current) {
        return;
      }
      if (responseData) {
        const mappedSetting = mapSettingResponse(responseData);
        const saveState = chatModelViewSaveStateRef.current;
        if (hasActiveChatModelViewSave(saveState)) {
          saveState.externalSnapshotPending = true;
          setSetting((current) => ({
            ...mappedSetting,
            settings: {
              ...mappedSetting.settings,
              chat: { ...mappedSetting.settings.chat, chat_model_view: current.settings.chat.chat_model_view },
            },
          }));
        } else {
          saveState.acknowledgedSettings = fromApiChatModelView(mappedSetting.settings.chat.chat_model_view);
          setSetting(mappedSetting);
        }
      }
    } catch (error) {
      if (reloadGeneration !== reloadGenerationRef.current) {
        return;
      }
      console.error("Failed to load user settings:", error);
      throw error;
    }
  }, [queryClient]);

  const reloadSetting = useCallback(async () => {
    await queryClient.cancelQueries({ queryKey: CACHE_KEYS.USER_SETTINGS });
    await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.USER_SETTINGS, refetchType: "none" });
    await loadSetting();
  }, [loadSetting, queryClient]);

  const reloadSettingRef = useLatestRef<() => Promise<void>>(reloadSetting);

  const flushChatModelViewSave = useCallback(() => {
    const saveState = chatModelViewSaveStateRef.current;
    saveState.saveTimer = null;
    const patches = saveState.pendingPatches.splice(0);
    if (patches.length === 0) return;
    saveState.inFlightBatches.push(patches);

    saveState.saveChain = saveState.saveChain
      .catch(() => undefined)
      .then(async () => {
        const nextSettings = applyQueuedChatModelViewPatches(saveState.acknowledgedSettings, [], patches);
        try {
          const savedSetting = await patches[0].save({ chat_model_view: toApiChatModelView(nextSettings) });
          applyChatModelViewSaveSuccess(saveState, patches, savedSetting, mountedRef.current, setSetting);
        } catch (error) {
          applyChatModelViewSaveFailure(saveState, patches, error, mountedRef.current, setSetting);
        }

        if (!hasActiveChatModelViewSave(saveState) && saveState.externalSnapshotPending) {
          saveState.externalSnapshotPending = false;
          void reloadSettingRef.current().catch(() => undefined);
        }
      });
  }, [reloadSettingRef]);

  const enqueueChatModelViewPatch = useCallback(
    (patch: ChatModelViewPatch, save: ChatModelViewSave, onError: ChatModelViewSaveFailure) => {
      const saveState = chatModelViewSaveStateRef.current;
      saveState.pendingPatches.push({ patch, save, onError });
      const optimisticSettings = applyQueuedChatModelViewPatches(
        saveState.acknowledgedSettings,
        saveState.inFlightBatches,
        saveState.pendingPatches,
      );
      setSetting((current) => ({
        ...current,
        settings: {
          ...current.settings,
          chat: { ...current.settings.chat, chat_model_view: toApiChatModelView(optimisticSettings) },
        },
      }));
      if (saveState.saveTimer !== null) clearTimeout(saveState.saveTimer);
      // lint: timer-lifecycle-exempt - legacy site, migrate to useTimeoutScheduler in the timer-lifecycle follow-up
      saveState.saveTimer = setTimeout(flushChatModelViewSave, CHAT_MODEL_VIEW_SAVE_DEBOUNCE_MS);
    },
    [flushChatModelViewSave],
  );

  const flushChatModelViewSaveRef = useLatestRef(flushChatModelViewSave);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      const saveState = chatModelViewSaveStateRef.current;
      if (saveState.saveTimer !== null) {
        clearTimeout(saveState.saveTimer);
        saveState.saveTimer = null;
      }
      flushChatModelViewSaveRef.current();
    };
  }, [flushChatModelViewSaveRef]);

  useEffect(() => {
    let cancelled = false;

    const loadInitialSetting = async () => {
      try {
        await loadSetting();
      } catch {
        // loadSetting owns logging; keep defaults on initial load.
        if (!bootstrapFallbackNotifiedRef.current) {
          bootstrapFallbackNotifiedRef.current = true;
          notifyRef.current({
            kind: "background-degradation",
            level: "warning",
            source: "settings",
            message: tRef.current("userSettings.messages.loadFallback"),
            dedupeKey: SETTING_BOOTSTRAP_FALLBACK_DEDUPE_KEY,
          });
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    };

    void loadInitialSetting();
    return () => {
      cancelled = true;
    };
  }, [loadSetting]);

  useEffect(() => {
    const reloadFromRecoveryHint = () =>
      reloadSetting().catch(() => {
        // reloadSetting owns logging; recovery hints must not create unhandled rejections.
      });
    const reloadWhenVisible = () => {
      if (document.visibilityState === "visible") {
        if (resumeReloadRef.current !== null) return;
        const reload = reloadFromRecoveryHint().finally(() => {
          resumeReloadRef.current = null;
        });
        resumeReloadRef.current = reload;
      }
    };

    const unsubscribe = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.SETTINGS_CHANGED, () => {
      void reloadFromRecoveryHint();
    });
    document.addEventListener("visibilitychange", reloadWhenVisible);
    window.addEventListener("focus", reloadWhenVisible);

    return () => {
      reloadGenerationRef.current += 1;
      resumeReloadRef.current = null;
      unsubscribe();
      document.removeEventListener("visibilitychange", reloadWhenVisible);
      window.removeEventListener("focus", reloadWhenVisible);
    };
  }, [reloadSetting]);

  return (
    <UserSettingContext.Provider value={{ setting, syncSetting, reloadSetting, enqueueChatModelViewPatch, isLoading }}>
      {children}
    </UserSettingContext.Provider>
  );
}

export function useUserSetting() {
  const context = useContext(UserSettingContext);
  if (context === undefined) {
    throw new Error("useUserSetting must be used within UserSettingProvider");
  }
  return context;
}

/** Fallback for app-global components that render outside UserSettingProvider. */
export function useOptionalUserSetting(): UserSettingContextType {
  const context = useContext(UserSettingContext);
  return (
    context ?? {
      setting: DEFAULT_SETTING,
      syncSetting: () => {},
      reloadSetting: async () => {},
      enqueueChatModelViewPatch: () => {},
      isLoading: false,
    }
  );
}
