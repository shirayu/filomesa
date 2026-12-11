import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useReducer, useRef } from "react";
import { useTranslation } from "react-i18next";
import { v4 as uuidv4 } from "uuid";
import { NotificationPortProvider } from "@/hooks/notificationPort";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { NotificationSettings } from "@/types/api/types.gen";
import type { OperationError } from "@/types/errors";
import type {
  ChatNotificationScope,
  NotificationEvent,
  NotificationHistoryItem,
  NotificationInput,
  NotificationPort,
  NotificationSource,
  OperationFailureReportOptions,
} from "@/types/notifications";
import { adaptOperationError } from "./adaptOperationError";
import { useChatNotificationScope } from "./chatNotificationScope";
import { useOptionalNotificationSettingsContext } from "./NotificationSettingsProvider";
import { NotificationScopeRegistry, notificationScopeKey, type ScopeLifecycle } from "./notificationScopeRegistry";
import { buildOperationFailureDedupeKey } from "./operationFailureDedupe";
import { type SonnerAdapter, sonnerAdapter } from "./sonnerAdapter";
import { createInitialState, notificationReducer } from "./store";
import { normalizeError, useApiErrorHandler } from "./useApiErrorHandler";

const DEFAULT_NOTIFICATION_SETTINGS: NotificationSettings =
  USER_SETTING_DEFAULTS.settings.notifications.notification_settings;

const isWorkflowSuppressed = (input: NotificationInput, settings: NotificationSettings): boolean =>
  input.kind === "user-message" &&
  input.source === "workflow" &&
  (settings.workflow_notifications_enabled ?? true) === false;

const shouldShowToast = (input: NotificationInput, settings: NotificationSettings): boolean => {
  if (input.level === "success" && (settings.show_success_toasts ?? true) === false) {
    return false;
  }
  if (input.level === "info" && (settings.show_info_toasts ?? true) === false) {
    return false;
  }
  return true;
};

const shouldRecordHistory = (input: NotificationInput, settings: NotificationSettings): boolean => {
  if (input.level === "success") {
    return (settings.record_success_history ?? false) === true;
  }
  if (input.level === "info") {
    return (settings.record_info_history ?? false) === true;
  }
  return true;
};

const applyErrorContextSetting = (input: NotificationInput, settings: NotificationSettings): NotificationInput => {
  if ((settings.save_error_context ?? true) !== false) {
    return input;
  }
  return input.details ? { ...input, details: { ...input.details, context: undefined } } : input;
};

interface NotificationHistoryContextValue {
  history: NotificationHistoryItem[];
}

interface NotificationActionsContextValue {
  notify: (event: NotificationInput) => string;
  reportOperationFailure: (error: OperationError, options: OperationFailureReportOptions) => string;
  dismiss: (id: string) => void;
  markRead: (id: string) => void;
  clearAll: () => void;
  clearRead: () => void;
  clearBySource: (source: NotificationSource) => void;
  activateScope: (scope: ChatNotificationScope, lifecycle: ScopeLifecycle) => void;
  deactivateScope: (scope: ChatNotificationScope) => boolean;
  promoteScope: (from: ChatNotificationScope, to: ChatNotificationScope) => boolean;
}

const NotificationHistoryContext = createContext<NotificationHistoryContextValue | null>(null);
const NotificationActionsContext = createContext<NotificationActionsContextValue | null>(null);

interface PendingScopeCleanup {
  historyCleared: boolean;
  toastDismissed: boolean;
}

export const NotificationProvider = ({
  children,
  adapter = sonnerAdapter,
  onViewDetails,
  viewDetailsLabel,
  settings = DEFAULT_NOTIFICATION_SETTINGS,
}: {
  children: ReactNode;
  adapter?: SonnerAdapter;
  onViewDetails?: (id: string) => void;
  viewDetailsLabel?: string;
  settings?: NotificationSettings;
}) => {
  const [state, dispatch] = useReducer(notificationReducer, undefined, createInitialState);
  const mountedRef = useRef(true);
  const scopeRegistryRef = useRef<NotificationScopeRegistry | null>(null);
  const pendingScopeCleanupRef = useRef<Map<string, PendingScopeCleanup>>(new Map());
  const { t } = useTranslation();

  if (!scopeRegistryRef.current) {
    scopeRegistryRef.current = new NotificationScopeRegistry();
  }

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const handleViewDetails = useCallback(
    (id: string) => {
      dispatch({ type: "markRead", id });
      onViewDetails?.(id);
    },
    [onViewDetails],
  );

  const notify = useCallback(
    (input: NotificationInput): string => {
      const id = input.dedupeKey ?? uuidv4();

      if (isWorkflowSuppressed(input, settings)) {
        return id;
      }

      const retainedInput = applyErrorContextSetting(input, settings);
      const resolvedScope = retainedInput.scope ? scopeRegistryRef.current?.resolve(retainedInput.scope) : undefined;
      if (retainedInput.scope && resolvedScope === undefined) {
        return id;
      }
      const event: NotificationEvent = {
        ...retainedInput,
        scope: resolvedScope,
        id,
        createdAt: Date.now(),
      };

      if (!mountedRef.current) {
        return event.id;
      }

      if (shouldShowToast(input, settings)) {
        adapter.show(event, { onViewDetails: handleViewDetails, viewDetailsLabel });
      }
      if (shouldRecordHistory(input, settings)) {
        dispatch({ type: "record", event, historyMaxItems: settings.history_max_items });
      }
      return event.id;
    },
    [adapter, handleViewDetails, viewDetailsLabel, settings],
  );

  const reportOperationFailure = useCallback(
    (error: OperationError, options: OperationFailureReportOptions): string => {
      const dedupeKey =
        options.dedupeScope === undefined
          ? undefined
          : buildOperationFailureDedupeKey({
              error,
              source: options.source,
              scope: `${options.dedupeScope}:${options.scope ? notificationScopeKey(options.scope) : "global"}`,
            });
      return notify(
        adaptOperationError(error, {
          source: options.source,
          operationMessage: options.operationMessage,
          dedupeKey,
          scope: options.scope,
          translateClientErrorCode: (clientErrorCode) => t(clientErrorCode),
        }),
      );
    },
    [notify, t],
  );

  const dismiss = useCallback((id: string) => dispatch({ type: "dismiss", id }), []);
  const markRead = useCallback((id: string) => dispatch({ type: "markRead", id }), []);
  const clearAll = useCallback(() => dispatch({ type: "clearAll" }), []);
  const clearRead = useCallback(() => dispatch({ type: "clearRead" }), []);
  const clearBySource = useCallback((source: NotificationSource) => dispatch({ type: "clearBySource", source }), []);
  const activateScope = useCallback((scope: ChatNotificationScope, lifecycle: ScopeLifecycle) => {
    scopeRegistryRef.current?.activate(scope, lifecycle);
  }, []);
  const deactivateScope = useCallback(
    (scope: ChatNotificationScope): boolean => {
      const scopeKey = notificationScopeKey(scope);
      const pendingCleanup = pendingScopeCleanupRef.current.get(scopeKey);
      if (!scopeRegistryRef.current?.deactivate(scope) && !pendingCleanup) {
        return true;
      }
      const cleanup = pendingCleanup ?? {
        historyCleared: false,
        toastDismissed: adapter.dismissByScope === undefined,
      };
      if (!cleanup.historyCleared) {
        dispatch({ type: "clearByScope", scope });
        cleanup.historyCleared = true;
      }
      if (!cleanup.toastDismissed) {
        try {
          adapter.dismissByScope?.(scope);
          cleanup.toastDismissed = true;
        } catch (error) {
          pendingScopeCleanupRef.current.set(scopeKey, cleanup);
          console.error("Failed to dismiss notification toasts for scope", error);
          return false;
        }
      }
      pendingScopeCleanupRef.current.delete(scopeKey);
      return true;
    },
    [adapter],
  );
  const promoteScope = useCallback(
    (from: ChatNotificationScope, to: ChatNotificationScope): boolean => {
      if (!scopeRegistryRef.current?.promote(from, to)) {
        return false;
      }
      dispatch({ type: "migrateScope", from, to });
      adapter.migrateScope?.(from, to);
      return true;
    },
    [adapter],
  );

  const actionsValue = useMemo<NotificationActionsContextValue>(
    () => ({
      notify,
      reportOperationFailure,
      dismiss,
      markRead,
      clearAll,
      clearRead,
      clearBySource,
      activateScope,
      deactivateScope,
      promoteScope,
    }),
    [
      notify,
      reportOperationFailure,
      dismiss,
      markRead,
      clearAll,
      clearRead,
      clearBySource,
      activateScope,
      deactivateScope,
      promoteScope,
    ],
  );

  const historyValue = useMemo<NotificationHistoryContextValue>(() => ({ history: state.history }), [state.history]);
  const settingsContext = useOptionalNotificationSettingsContext();
  const notificationPort = useMemo<NotificationPort>(
    () => ({
      actions: actionsValue,
      useApiErrorHandler,
      useChatNotificationScope,
      setSettings: settingsContext?.setSettings ?? (() => undefined),
      normalizeError,
    }),
    [actionsValue, settingsContext?.setSettings],
  );

  return (
    <NotificationActionsContext.Provider value={actionsValue}>
      <NotificationHistoryContext.Provider value={historyValue}>
        <NotificationPortProvider value={notificationPort}>{children}</NotificationPortProvider>
      </NotificationHistoryContext.Provider>
    </NotificationActionsContext.Provider>
  );
};

export const useNotificationHistory = (): NotificationHistoryItem[] => {
  const ctx = useContext(NotificationHistoryContext);
  if (!ctx) {
    throw new Error("useNotificationHistory must be used within a NotificationProvider");
  }
  return ctx.history;
};

export const useNotificationActions = (): NotificationActionsContextValue => {
  const ctx = useContext(NotificationActionsContext);
  if (!ctx) {
    throw new Error("useNotificationActions must be used within a NotificationProvider");
  }
  return ctx;
};

export const useOptionalNotificationActions = (): NotificationActionsContextValue | null =>
  useContext(NotificationActionsContext);
