import {
  CLIENT_ERROR_CODE,
  type ClientCodedError,
  type ClientDetailedError,
  type ClientErrorCode,
  isClientCodedError,
  isClientDetailedError,
  type OperationError,
} from "@/types/errors";
import type {
  ChatNotificationScope,
  NotificationDetails,
  NotificationSource,
  OperationFailureNotificationInput,
} from "@/types/notifications";
import { redactClientContext } from "./redact";

export type OperationErrorNotificationInput = OperationFailureNotificationInput;

/**
 * Closed opt-in for using a recognized client code's translation as the toast
 * operation message instead of the caller's fixed fallback. "client-coded" is
 * the only value; there is no boolean or callback escape hatch so callers
 * cannot smuggle raw text into the toast body through this contract.
 */
export type ReasonSpecificOperationMessageOptIn = "client-coded";

interface AdaptOperationErrorOptions {
  source: NotificationSource;
  operationMessage: string;
  dedupeKey?: string;
  scope?: ChatNotificationScope;
  translateClientErrorCode: (code: ClientErrorCode) => string;
}

const toNotificationDetails = (
  error: OperationError,
  backendError: boolean,
  clientCause: ClientCodedError | null,
  recognizedClientError: boolean,
  detailedCause: ClientDetailedError | null,
  recognizedDetailedError: boolean,
): NotificationDetails | undefined => {
  if (backendError && (error.detail !== undefined || error.context !== undefined)) {
    return { detail: error.detail, context: error.context };
  }
  if (recognizedClientError && clientCause?.context) {
    return { context: redactClientContext(clientCause.context) };
  }
  if (recognizedDetailedError && detailedCause && error.code !== CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION) {
    return { detail: detailedCause.safeDetail };
  }
  return undefined;
};

/**
 * Resolves the safe operation message for a failure: a recognized client
 * code's translation when the caller opted in, otherwise the caller's fixed
 * fallback message. Never reads raw message/detail/context/cause.
 */
export const resolveOperationMessage = (
  error: unknown,
  fallbackMessage: string,
  translateClientErrorCode: (code: ClientErrorCode) => string,
  optIn?: ReasonSpecificOperationMessageOptIn,
): string => {
  if (optIn === "client-coded" && isClientCodedError(error)) {
    return translateClientErrorCode(error.code);
  }
  return fallbackMessage;
};

export const adaptOperationError = (
  error: OperationError,
  options: AdaptOperationErrorOptions,
): OperationErrorNotificationInput => {
  const backendError = error.source === "api" && error.code !== undefined;
  const clientCause = isClientCodedError(error.cause) ? error.cause : null;
  const recognizedClientError = error.source === "client" && clientCause !== null && error.code === clientCause.code;
  const detailedCause = isClientDetailedError(error.cause) ? error.cause : null;
  const recognizedDetailedError =
    error.source === "client" && detailedCause !== null && error.code === detailedCause.code;
  const details = toNotificationDetails(
    error,
    backendError,
    clientCause,
    recognizedClientError,
    detailedCause,
    recognizedDetailedError,
  );

  return {
    kind: "operation-failure",
    level: "error",
    source: options.source,
    message: options.operationMessage,
    ...(details ? { details } : {}),
    error: backendError
      ? {
          code: error.code,
          reason: error.message,
          retryable: error.retryable,
          errorId: error.errorId,
          requestCorrelationId: error.requestCorrelationId,
          actionId: error.actionId,
          sessionId: error.sessionId,
          timestamp: error.timestamp,
          debug: error.debug,
        }
      : recognizedClientError
        ? {
            code: clientCause.code,
            reason: options.translateClientErrorCode(clientCause.code),
            retryable: error.retryable,
          }
        : recognizedDetailedError
          ? {
              code: detailedCause.code,
              reason: error.message,
              retryable: error.retryable,
            }
          : { retryable: error.retryable },
    dedupeKey: options.dedupeKey,
    ...(options.scope ? { scope: options.scope } : {}),
  };
};
