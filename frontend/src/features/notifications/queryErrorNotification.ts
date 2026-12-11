import type { QueryKey } from "@tanstack/react-query";
import type { TFunction } from "i18next";
import { normalizeApiError } from "@/hooks/api/apiError";
import type { ClientErrorCode } from "@/types/errors";
import type { QueryErrorNotificationMeta } from "@/types/notificationQuery";
import type { OperationFailureNotificationInput } from "@/types/notifications";
import { collapseWhitespace } from "@/utils/whitespace";
import { adaptOperationError, resolveOperationMessage } from "./adaptOperationError";
import { normalizeError } from "./useApiErrorHandler";

const DEDUPE_WINDOW_MS = 30_000;
const MAX_KEY_SUMMARY_LENGTH = 200;

export type { QueryErrorNotificationMeta } from "@/types/notificationQuery";

export type QueryErrorNotification = OperationFailureNotificationInput;

export interface QueryErrorNotificationInput {
  error: unknown;
  kind: "query" | "mutation";
  t: TFunction;
  key?: QueryKey;
  meta?: QueryErrorNotificationMeta;
  failureCount?: number;
  now?: number;
}

const normalizeText = (value: string | null | undefined): string => {
  return collapseWhitespace(value ?? "");
};

const truncate = (value: string): string =>
  value.length > MAX_KEY_SUMMARY_LENGTH ? `${value.slice(0, MAX_KEY_SUMMARY_LENGTH)}... [truncated]` : value;

const summarizeKey = (key: QueryKey | undefined): string | undefined => {
  if (!key) {
    return undefined;
  }
  try {
    return truncate(JSON.stringify(key));
  } catch {
    return truncate(String(key));
  }
};

const errorName = (error: unknown): string => {
  return error instanceof Error ? error.name || "Error" : typeof error;
};

const errorMessage = (error: unknown): string => {
  if (error instanceof Error) {
    return error.message;
  }
  if (typeof error === "string") {
    return error;
  }
  if (error && typeof error === "object" && "detail" in error && typeof error.detail === "string") {
    return error.detail;
  }
  if (error && typeof error === "object" && "message" in error && typeof error.message === "string") {
    return error.message;
  }
  return String(error);
};

const hashString = (value: string): string => {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash * 31 + value.charCodeAt(index)) | 0;
  }
  return Math.abs(hash).toString(36);
};

const buildQueryErrorDedupeKey = ({
  error,
  kind,
  key,
  meta,
  now = Date.now(),
}: Omit<QueryErrorNotificationInput, "t" | "failureCount">): string => {
  const normalized = normalizeApiError(error);
  const source = meta?.notificationSource ?? "api";
  const bucket = Math.floor(now / DEDUPE_WINDOW_MS);
  const signature = [
    "query-error",
    source,
    kind,
    meta?.notificationDedupeScope ?? "",
    meta?.notificationScope ? String(meta.notificationScope) : "",
    normalized.code ?? "",
    normalized.status ?? "",
    normalizeText(errorName(error)),
    normalizeText(errorMessage(error)),
    summarizeKey(key) ?? "",
  ].join("|");
  return `query-error:${bucket}:${hashString(signature)}`;
};

export const createQueryErrorNotification = ({
  error,
  kind,
  key,
  meta,
  t,
  now,
}: QueryErrorNotificationInput): QueryErrorNotification => {
  const fallbackOperationMessage = meta?.notificationOperationMessage;
  if (!fallbackOperationMessage) {
    throw new Error("Query notification metadata requires an operation message");
  }
  const translateClientErrorCode = (clientErrorCode: ClientErrorCode) => t(clientErrorCode);
  const operationMessage = resolveOperationMessage(
    error,
    fallbackOperationMessage,
    translateClientErrorCode,
    meta?.notificationReasonSpecificOperationMessage,
  );
  const operationError = normalizeError(error, fallbackOperationMessage, t);
  const source = meta?.notificationSource ?? "api";
  return adaptOperationError(operationError, {
    source,
    operationMessage,
    dedupeKey: buildQueryErrorDedupeKey({ error, kind, key, meta, now }),
    translateClientErrorCode,
    scope: meta?.notificationScope,
  });
};
