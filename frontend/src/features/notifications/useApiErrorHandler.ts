import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { useChatNotificationScope } from "@/features/notifications/chatNotificationScope";
import { useNotificationActions } from "@/features/notifications/NotificationProvider";
import { redactClientContext } from "@/features/notifications/redact";
import { markErrorReported } from "@/features/notifications/reportedErrorRegistry";
import type { ErrorResponse } from "@/types/api/types.gen";
import { parseErrorResponse } from "@/types/errorResponse";
import {
  CLIENT_ERROR_CODE,
  type ClientErrorCode,
  isBackendResponseError,
  isClientCodedError,
  isClientDetailedError,
  type OperationError,
} from "@/types/errors";
import type { ReasonSpecificOperationMessageOptIn } from "@/types/notificationQuery";
import type { NotificationSource, OperationFailureReportOptions } from "@/types/notifications";
import { resolveOperationMessage } from "./adaptOperationError";

const extractMessageFromObject = (error: unknown): string | null => {
  if (!(error && typeof error === "object")) {
    return null;
  }

  if ("detail" in error && typeof error.detail === "string") {
    return error.detail;
  }

  if ("message" in error && typeof error.message === "string") {
    return error.message;
  }

  return null;
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const extractContextFromError = (error: unknown): Record<string, unknown> | null => {
  if (!isRecord(error) || !("context" in error)) return null;
  const { context } = error;
  if (isRecord(context)) {
    return context;
  }
  return null;
};

const normalizeBackendResponse = (
  error: ErrorResponse,
  cause: unknown,
  t: (key: string) => string,
): OperationError => ({
  source: "api",
  code: error.error_code,
  message: t(error.error_code),
  detail: error.detail,
  context: error.context,
  retryable: false,
  cause,
  errorId: error.error_id,
  requestCorrelationId: error.request_correlation_id,
  actionId: error.action_id,
  sessionId: error.session_id,
  timestamp: error.timestamp,
  debug: error.debug,
});

export const normalizeError = (error: unknown, defaultMessage: string, t: (key: string) => string): OperationError => {
  if (isBackendResponseError(error)) {
    return normalizeBackendResponse(error.response, error, t);
  }

  const errorResponse = parseErrorResponse(error);
  if (errorResponse) {
    return normalizeBackendResponse(errorResponse, error, t);
  }

  if (isClientCodedError(error)) {
    const clientErrorCode = error.code;
    return {
      source: "client",
      code: clientErrorCode,
      message: t(clientErrorCode),
      context: redactClientContext(error.context),
      retryable: false,
      cause: error,
    };
  }

  if (isClientDetailedError(error)) {
    const clientErrorCode = error.code;
    return {
      source: "client",
      code: clientErrorCode,
      message: t(clientErrorCode),
      detail: error.safeDetail,
      ...(clientErrorCode === CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION ? { safeDetail: error.safeDetail } : {}),
      retryable: false,
      cause: error,
    };
  }

  const objectMessage = extractMessageFromObject(error);
  if (objectMessage) {
    return {
      source: "client",
      message: objectMessage,
      context: extractContextFromError(error),
      retryable: false,
      cause: error,
    };
  }

  if (typeof error === "string") {
    return { source: "client", message: error, retryable: false, cause: error };
  }

  return { source: "client", message: defaultMessage, retryable: false, cause: error };
};

export const useApiErrorHandler = (source: NotificationSource) => {
  const { t } = useTranslation();
  const { notify, reportOperationFailure } = useNotificationActions();
  const notificationScope = useChatNotificationScope();
  const normalizeErrorForOwner = useCallback(
    (error: unknown, defaultMessage: string, translate: (key: string) => string = t) =>
      normalizeError(error, defaultMessage, translate),
    // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misses a dependency read by a default parameter
    [t],
  );

  const extractErrorMessage = useCallback(
    (error: unknown, defaultMessage: string): string | OperationError => {
      const normalized = normalizeError(error, defaultMessage, t);
      if (normalized.code) {
        return normalized;
      }
      return normalized.message;
    },
    [t],
  );

  const handleSuccess = useCallback(
    (message: string) => {
      notify({
        kind: "user-message",
        level: "success",
        source,
        message,
        ...(notificationScope ? { scope: notificationScope } : {}),
      });
    },
    [notificationScope, notify, source],
  );

  const handleError = useCallback(
    (
      error: unknown,
      defaultMessage: string,
      dedupeScope?: string,
      reasonSpecificOperationMessage?: ReasonSpecificOperationMessageOptIn,
    ): string | OperationError => {
      const normalized = normalizeError(error, defaultMessage, t);
      const operationMessage = resolveOperationMessage(
        error,
        defaultMessage,
        (clientErrorCode: ClientErrorCode) => t(clientErrorCode),
        reasonSpecificOperationMessage,
      );
      reportOperationFailure(normalized, {
        source,
        operationMessage,
        dedupeScope,
        ...(notificationScope ? { scope: notificationScope } : {}),
      });
      // Callers commonly rethrow `error` after handleError to also fail their
      // own awaited call; mark it so a later unhandledrejection for the same
      // object doesn't produce a second, generic runtime-failure toast.
      markErrorReported(error);
      return normalized.code ? normalized : normalized.message;
    },
    [notificationScope, t, reportOperationFailure, source],
  );

  /**
   * Toast notification for an already-normalized OperationError.
   * Use this when the error source is already determined (e.g. after setError).
   * Unlike handleError, this does not re-normalize the error.
   */
  const notifyError = useCallback(
    (error: OperationError, options: OperationFailureReportOptions) => {
      const scope = options.scope ?? notificationScope;
      reportOperationFailure(error, scope ? { ...options, scope } : options);
    },
    [notificationScope, reportOperationFailure],
  );

  return { normalizeError: normalizeErrorForOwner, handleSuccess, handleError, extractErrorMessage, notifyError };
};
