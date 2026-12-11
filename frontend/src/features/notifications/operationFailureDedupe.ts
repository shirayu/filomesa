import type { OperationError } from "@/types/errors";
import type { NotificationSource } from "@/types/notifications";
import { collapseWhitespace } from "@/utils/whitespace";

const DEDUPE_WINDOW_MS = 30_000;

interface OperationFailureDedupeKeyInput {
  error: OperationError;
  source: NotificationSource;
  scope: string;
  now?: number;
}

const normalizeText = (value: string | null | undefined): string => {
  return collapseWhitespace(value ?? "");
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

export const buildOperationFailureDedupeKey = ({
  error,
  source,
  scope,
  now = Date.now(),
}: OperationFailureDedupeKeyInput): string => {
  const fingerprintSource = error.cause ?? error;
  const bucket = Math.floor(now / DEDUPE_WINDOW_MS);
  const signature = [
    "operation-failure",
    source,
    scope,
    error.source,
    error.code ?? "",
    normalizeText(errorName(fingerprintSource)),
    normalizeText(errorMessage(fingerprintSource)),
    error.retryable ? "retryable" : "not-retryable",
  ].join("|");
  return `operation-failure:${bucket}:${hashString(signature)}`;
};
