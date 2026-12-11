import { CsrfCookieLostError, CsrfCookieNotStoredError } from "@/lib/csrfPreparation";
import { AUTH_ERROR_CODE, type ErrorCode } from "@/types/api/contracts.gen";
import type { ErrorResponse } from "@/types/api/types.gen";
import { parseErrorResponse } from "@/types/errorResponse";

export interface NormalizedApiError {
  readonly original: unknown;
  readonly status: number | null;
  readonly errorResponse: ErrorResponse | null;
  readonly code: ErrorCode | null;
  readonly category: string | null;
  readonly kind: "definite-auth" | "transient" | "unknown";
}

export type ApiErrorWithStatus = ErrorResponse & {
  readonly status?: number;
};

const DEFINITE_AUTH_ERROR_CODES: ReadonlySet<ErrorCode> = new Set([
  AUTH_ERROR_CODE.TOKEN_INVALID,
  AUTH_ERROR_CODE.TOKEN_EXPIRED,
  AUTH_ERROR_CODE.TOKEN_MISSING,
  AUTH_ERROR_CODE.CSRF_TOKEN_INVALID,
  AUTH_ERROR_CODE.USER_INACTIVE,
  AUTH_ERROR_CODE.USER_NOT_FOUND,
  AUTH_ERROR_CODE.USER_ID_MISSING,
]);

const TRANSIENT_AUTH_ERROR_CODES: ReadonlySet<ErrorCode> = new Set([AUTH_ERROR_CODE.CSRF_TOKEN_MISSING]);

const TRANSIENT_STATUSES = new Set([408, 429]);

const isRecord = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === "object";

const getErrorStatus = (error: unknown): number | null => {
  if (!isRecord(error)) {
    return null;
  }

  if (typeof error.status === "number") {
    return error.status;
  }

  const context = error.context;
  if (isRecord(context) && typeof context.status_code === "number") {
    return context.status_code;
  }

  return null;
};

const isDomException = (error: unknown): boolean =>
  typeof DOMException !== "undefined" && error instanceof DOMException;

const isTransportError = (error: unknown): boolean =>
  error instanceof TypeError || isDomException(error) || (error instanceof Error && error.name === "AbortError");

export const normalizeApiError = (error: unknown): NormalizedApiError => {
  if (error instanceof CsrfCookieNotStoredError) {
    return {
      original: error,
      status: null,
      errorResponse: null,
      code: AUTH_ERROR_CODE.CSRF_TOKEN_MISSING,
      category: null,
      kind: "transient",
    };
  }

  if (error instanceof CsrfCookieLostError) {
    return { original: error, status: null, errorResponse: null, code: null, category: null, kind: "transient" };
  }

  const status = getErrorStatus(error);
  const errorResponse = parseErrorResponse(error);
  const code = errorResponse?.error_code ?? null;
  const category = errorResponse?.category ?? null;

  if (code !== null && DEFINITE_AUTH_ERROR_CODES.has(code)) {
    return { original: error, status, errorResponse, code, category, kind: "definite-auth" };
  }

  if (
    (code !== null && TRANSIENT_AUTH_ERROR_CODES.has(code)) ||
    (status !== null && (TRANSIENT_STATUSES.has(status) || status >= 500)) ||
    isTransportError(error)
  ) {
    return { original: error, status, errorResponse, code, category, kind: "transient" };
  }

  if (status === 401 || status === 403) {
    return { original: error, status, errorResponse, code, category, kind: "definite-auth" };
  }

  return { original: error, status, errorResponse, code, category, kind: "unknown" };
};

export const isDefiniteAuthFailure = (error: unknown): boolean => normalizeApiError(error).kind === "definite-auth";

export const shouldRetryApiError = (error: unknown): boolean => {
  const normalized = normalizeApiError(error);
  if (normalized.kind === "definite-auth") {
    return false;
  }

  if (normalized.status === 404) {
    return false;
  }

  return true;
};
