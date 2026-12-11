import type { TFunction } from "i18next";
import { normalizeApiError } from "@/hooks/api/apiError";
import type { ErrorResponse } from "@/types/api/types.gen";
import { parseErrorResponse } from "@/types/errorResponse";
import type { NotificationSource, RuntimeFailureNotificationInput } from "@/types/notifications";
import { collapseWhitespace } from "@/utils/whitespace";
import { redactClientContext } from "./redact";

const DEDUPE_WINDOW_MS = 30_000;
const STACK_LINES_LIMIT = 6;
const BENIGN_RESIZE_OBSERVER_MESSAGES = new Set([
  "ResizeObserver loop completed with undelivered notifications.",
  "ResizeObserver loop limit exceeded",
]);

export type RuntimeErrorKind = "render" | "global-error" | "unhandledrejection";

interface RuntimeErrorNotificationInput {
  kind: RuntimeErrorKind;
  reason: unknown;
  filename?: string;
  lineno?: number;
  colno?: number;
  componentStack?: string | null;
  eventType?: string;
  now?: number;
}

export type RuntimeErrorNotification = RuntimeFailureNotificationInput;

const toErrorName = (reason: unknown, errorResponse: ErrorResponse | null): string => {
  if (errorResponse) {
    return errorResponse.error_code;
  }
  return reason instanceof Error ? reason.name || "Error" : typeof reason;
};

const toMessage = (reason: unknown, errorResponse: ErrorResponse | null): string => {
  if (errorResponse) {
    return errorResponse.detail ?? errorResponse.error_code;
  }
  if (reason instanceof Error) {
    return reason.message;
  }
  if (typeof reason === "string") {
    return reason;
  }
  if (reason === null) {
    return "null";
  }
  if (reason === undefined) {
    return "undefined";
  }
  if (typeof reason === "object") {
    return reason.constructor?.name ?? "Object";
  }
  return String(reason);
};

export const isBenignResizeObserverLoopError = (reason: unknown): boolean => {
  if (reason instanceof Error) {
    return BENIGN_RESIZE_OBSERVER_MESSAGES.has(reason.message);
  }
  if (typeof reason === "string") {
    return BENIGN_RESIZE_OBSERVER_MESSAGES.has(reason);
  }
  return false;
};

const normalizeText = (value: string | null | undefined): string => {
  return collapseWhitespace(value ?? "");
};

const stackSummary = (reason: unknown): string | undefined => {
  if (!(reason instanceof Error) || !reason.stack) {
    return undefined;
  }
  return reason.stack
    .split("\n")
    .slice(0, STACK_LINES_LIMIT)
    .map((line) => line.trim())
    .join("\n");
};

const hashString = (value: string): string => {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash * 31 + value.charCodeAt(index)) | 0;
  }
  return Math.abs(hash).toString(36);
};

const buildRuntimeErrorDedupeKey = (
  { reason, now = Date.now() }: RuntimeErrorNotificationInput,
  errorResponse: ErrorResponse | null,
): string => {
  const bucket = Math.floor(now / DEDUPE_WINDOW_MS);
  const signature = [
    "runtime",
    "system",
    toErrorName(reason, errorResponse),
    normalizeText(toMessage(reason, errorResponse)),
    normalizeText(stackSummary(reason)),
  ].join("|");
  return `runtime:${bucket}:${hashString(signature)}`;
};

export const createRuntimeErrorNotification = (
  input: RuntimeErrorNotificationInput,
  t: TFunction,
): RuntimeErrorNotification => {
  const errorResponse = parseErrorResponse(input.reason);
  const messageSummary = normalizeText(toMessage(input.reason, errorResponse));
  const stack = stackSummary(input.reason);

  if (errorResponse) {
    const normalizedApi = normalizeApiError(errorResponse);
    const source: NotificationSource = "api";
    const message = t(errorResponse.error_code);
    return {
      kind: "runtime-failure",
      level: "error",
      source,
      message,
      details: {
        detail: errorResponse.detail ?? t("notifications.runtime.detail"),
        context: errorResponse.context,
      },
      error: {
        code: normalizedApi.code ?? undefined,
        reason: message,
        retryable: false,
        errorId: errorResponse.error_id,
        requestCorrelationId: errorResponse.request_correlation_id,
        actionId: errorResponse.action_id,
        sessionId: errorResponse.session_id,
        timestamp: errorResponse.timestamp,
        debug: errorResponse.debug,
      },
      dedupeKey: buildRuntimeErrorDedupeKey(input, errorResponse),
    };
  }

  const context = redactClientContext({
    error_name: toErrorName(input.reason, errorResponse),
    message_summary: messageSummary,
    stack_summary: stack,
    filename: input.filename,
    lineno: input.lineno,
    colno: input.colno,
    component_stack: input.componentStack ?? undefined,
    event_type: input.eventType ?? input.kind,
  });

  return {
    kind: "runtime-failure",
    level: "error",
    source: "system",
    message: t("notifications.runtime.message"),
    details: { detail: t("notifications.runtime.detail"), context },
    error: {
      retryable: false,
    },
    dedupeKey: buildRuntimeErrorDedupeKey(input, errorResponse),
  };
};
