import type { ErrorDebugDetails, NotificationSettings } from "@/types/api/types.gen";
import type { OperationError, OperationErrorCode } from "@/types/errors";
import type {
  ActionId,
  ChatNotificationScopeId,
  ErrorId,
  RequestCorrelationId,
  SessionId,
} from "@/types/semantic-types.gen";

export const NOTIFICATION_LEVEL = {
  INFO: "info",
  SUCCESS: "success",
  WARNING: "warning",
  ERROR: "error",
} as const;

export const NOTIFICATION_LEVELS = [
  NOTIFICATION_LEVEL.INFO,
  NOTIFICATION_LEVEL.SUCCESS,
  NOTIFICATION_LEVEL.WARNING,
  NOTIFICATION_LEVEL.ERROR,
] as const;

export type NotificationLevel = (typeof NOTIFICATION_LEVELS)[number];

const NOTIFICATION_SOURCE = {
  API: "api",
  WORKFLOW: "workflow",
  CHAT: "chat",
  MEDIA: "media",
  SETTINGS: "settings",
  AUTH: "auth",
  SYSTEM: "system",
} as const;

export const NOTIFICATION_SOURCES = [
  NOTIFICATION_SOURCE.API,
  NOTIFICATION_SOURCE.WORKFLOW,
  NOTIFICATION_SOURCE.CHAT,
  NOTIFICATION_SOURCE.MEDIA,
  NOTIFICATION_SOURCE.SETTINGS,
  NOTIFICATION_SOURCE.AUTH,
  NOTIFICATION_SOURCE.SYSTEM,
] as const;

export type NotificationSource = (typeof NOTIFICATION_SOURCES)[number];

export type NotificationHistoryPolicy = "record" | "discard";
export type ChatNotificationScope = ChatNotificationScopeId | SessionId;

export interface NotificationDetails {
  detail?: string | null;
  context?: Record<string, unknown> | null;
}

export interface NotificationErrorDetails {
  code?: OperationErrorCode;
  reason?: string;
  retryable?: boolean;
  errorId?: ErrorId;
  requestCorrelationId?: RequestCorrelationId | null;
  actionId?: ActionId | null;
  sessionId?: SessionId | null;
  timestamp?: string | null;
  debug?: ErrorDebugDetails | null;
}

export interface NotificationAction {
  label: string;
  onSelect: () => void;
}

export interface NotificationInputBase {
  source: NotificationSource;
  title?: string;
  message: string;
  details?: NotificationDetails;
  dedupeKey?: string;
  historyPolicy?: NotificationHistoryPolicy;
  actions?: NotificationAction[];
  scope?: ChatNotificationScope;
}

export interface UserMessageNotificationInput extends NotificationInputBase {
  kind: "user-message";
  level: NotificationLevel;
  error?: NotificationErrorDetails;
}

export interface OperationFailureNotificationInput extends NotificationInputBase {
  kind: "operation-failure";
  level: "error";
  error: NotificationErrorDetails;
}

export interface RuntimeFailureNotificationInput extends NotificationInputBase {
  kind: "runtime-failure";
  level: "error";
  error: NotificationErrorDetails;
}

export interface BackgroundDegradationNotificationInput extends NotificationInputBase {
  kind: "background-degradation";
  level: "warning";
  error?: never;
}

export type NotificationInput =
  | UserMessageNotificationInput
  | OperationFailureNotificationInput
  | RuntimeFailureNotificationInput
  | BackgroundDegradationNotificationInput;

export type NotificationEvent = NotificationInput & { id: string; createdAt: number };
export type NotificationHistoryItem = Omit<NotificationEvent, "actions" | "dedupeKey" | "historyPolicy"> & {
  read: boolean;
};

export interface OperationFailureReportOptions {
  source: NotificationSource;
  operationMessage: string;
  dedupeScope?: string;
  scope?: ChatNotificationScope;
}

export interface NotificationActions {
  notify: (event: NotificationInput) => string;
  reportOperationFailure: (error: OperationError, options: OperationFailureReportOptions) => string;
  dismiss: (id: string) => void;
  markRead: (id: string) => void;
  clearAll: () => void;
  clearRead: () => void;
  clearBySource: (source: NotificationSource) => void;
  activateScope: (scope: ChatNotificationScope, lifecycle: "session" | "temporary") => void;
  deactivateScope: (scope: ChatNotificationScope) => boolean;
  promoteScope: (from: ChatNotificationScope, to: ChatNotificationScope) => boolean;
}

export interface ApiErrorHandler {
  normalizeError: (error: unknown, defaultMessage: string, t?: (key: string) => string) => OperationError;
  handleSuccess: (message: string) => void;
  handleError: (
    error: unknown,
    defaultMessage: string,
    dedupeScope?: string,
    reasonSpecificOperationMessage?: "client-coded",
  ) => string | OperationError;
  extractErrorMessage: (error: unknown, defaultMessage: string) => string | OperationError;
  notifyError: (error: OperationError, options: OperationFailureReportOptions) => void;
}

export interface NotificationPort {
  actions: NotificationActions;
  useApiErrorHandler: (source: NotificationSource) => ApiErrorHandler;
  useChatNotificationScope: () => ChatNotificationScope | undefined;
  setSettings: (settings: NotificationSettings) => void;
  normalizeError: (error: unknown, defaultMessage: string, t: (key: string) => string) => OperationError;
}
