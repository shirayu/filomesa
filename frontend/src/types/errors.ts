import { v4 as uuidV4 } from "uuid";
import type { z } from "zod";
import {
  AUTH_ERROR_CODE,
  CHAT_ERROR_CODE,
  DATABASE_ERROR_CODE,
  type ErrorCode,
  EXTERNAL_API_ERROR_CODE,
  type ExternalApiErrorCode,
  MEDIA_ERROR_CODE,
  PROVIDER_ERROR_CODE,
  type ProviderErrorCode,
  SERVER_ERROR_CODE,
  VALIDATION_ERROR_CODE,
} from "@/types/api/contracts.gen";
import type { ErrorDebugDetails, ErrorResponse } from "@/types/api/types.gen";
import { parseErrorResponse } from "@/types/errorResponse";
import type { ActionId, ErrorId, RequestCorrelationId, SessionId } from "@/types/semantic-types.gen";
import { parseErrorId } from "@/types/semantic-types.gen";

export type { ErrorCode };

/** Create an occurrence identity for a frontend-owned response-shaped error. */
export const createErrorId = () => parseErrorId(uuidV4());

/** A validated backend error carried across frontend error boundaries. */
export class BackendResponseError extends Error {
  readonly response: ErrorResponse;

  constructor(response: unknown) {
    const parsedResponse = parseErrorResponse(response);
    if (!parsedResponse) {
      throw new TypeError("BackendResponseError requires a valid ErrorResponse.");
    }
    super(parsedResponse.detail ?? parsedResponse.error_code);
    this.name = "BackendResponseError";
    this.response = parsedResponse;
  }
}

export const isBackendResponseError = (error: unknown): error is BackendResponseError =>
  error instanceof BackendResponseError;

const ERROR_CODE_VALUES = [
  ...Object.values(AUTH_ERROR_CODE),
  ...Object.values(CHAT_ERROR_CODE),
  ...Object.values(DATABASE_ERROR_CODE),
  ...Object.values(EXTERNAL_API_ERROR_CODE),
  ...Object.values(MEDIA_ERROR_CODE),
  ...Object.values(PROVIDER_ERROR_CODE),
  ...Object.values(SERVER_ERROR_CODE),
  ...Object.values(VALIDATION_ERROR_CODE),
];

const PROVIDER_ERROR_CODE_VALUES = Object.values(PROVIDER_ERROR_CODE);
const EXTERNAL_API_ERROR_CODE_VALUES = Object.values(EXTERNAL_API_ERROR_CODE);

const includesValue = <Value extends string>(values: readonly Value[], value: string): value is Value =>
  values.some((candidate) => candidate === value);

export const parseErrorCode = (value: unknown): ErrorCode | null => {
  if (typeof value !== "string" || !includesValue(ERROR_CODE_VALUES, value)) {
    return null;
  }
  return value;
};

/**
 * Frontend-owned client error vocabulary. Values are i18n keys under the
 * `error.client` namespace, following the same code-is-i18n-key convention as
 * backend-owned ErrorCode. Only failures with a safe, generic, closed
 * translation belong here; never fold raw client message/detail/context into
 * this set. See docs/frontend/architecture/notifications.md.
 */
export const CLIENT_ERROR_CODE = {
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  TITLE_GENERATION_MESSAGES_REQUIRED: "error.client.titleGeneration.messagesRequired",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  TITLE_GENERATION_EMPTY_RESULT: "error.client.titleGeneration.emptyResult",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  TITLE_GENERATION_INVALID_RESPONSE: "error.client.titleGeneration.invalidResponse",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  TITLE_GENERATION_NO_VALID_CANDIDATES: "error.client.titleGeneration.noValidCandidates",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  MEDIA_DELETE_EMPTY_RESPONSE: "error.client.media.deleteEmptyResponse",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  MEDIA_CLEANUP_EMPTY_RESPONSE: "error.client.media.cleanupEmptyResponse",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  CHAT_SESSION_LIST_EMPTY_RESPONSE: "error.client.chatSessions.listEmptyResponse",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  SETTINGS_UPDATE_RESPONSE_MISSING: "error.client.settings.updateResponseMissing",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  SETTINGS_CATALOG_REFRESH_RESPONSE_MISSING: "error.client.settings.catalogRefreshResponseMissing",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  WORKFLOW_CONDITION_INVALID: "error.client.workflow.conditionInvalid",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  WORKFLOW_EXECUTION_SAVE_UNSUPPORTED: "error.client.workflow.executionSaveUnsupported",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  CHAT_REQUEST_VALIDATION: "error.client.chatRequestValidation",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  LOGIN_TIMEOUT: "error.client.auth.loginTimeout",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  LOGIN_NETWORK: "error.client.auth.loginNetwork",
  // lint: contract-literal-ok - frontend-owned closed set's single runtime definition site; not a backend/generated contract.
  LOGIN_UNKNOWN: "error.client.auth.loginUnknown",
} as const;

export type ClientErrorCode = (typeof CLIENT_ERROR_CODE)[keyof typeof CLIENT_ERROR_CODE];

export type ClientErrorContextValue =
  | boolean
  | number
  | "export"
  | "media"
  | "maintenance"
  | "chat-streaming"
  | "model-selector"
  | "llm-catalog";
export type ClientErrorContext = Readonly<Record<string, ClientErrorContextValue>>;

const CLIENT_ERROR_CODE_VALUES = Object.values(CLIENT_ERROR_CODE);

const parseClientErrorCode = (value: unknown): ClientErrorCode | null => {
  if (typeof value !== "string" || !includesValue(CLIENT_ERROR_CODE_VALUES, value)) {
    return null;
  }
  return value;
};

/**
 * Frontend-owned closed error thrown by production code that wants a safe,
 * translated notification reason without carrying raw message/detail/context.
 * The public constructor only accepts a recognized code and an optional
 * internal-diagnostics cause and an optional safe diagnostic context; it cannot
 * be constructed with arbitrary text, response data, or Error values.
 */
export class ClientCodedError extends Error {
  readonly code: ClientErrorCode;
  readonly cause?: unknown;
  readonly context?: ClientErrorContext;

  constructor(code: ClientErrorCode, cause?: unknown, context?: ClientErrorContext) {
    super(code);
    this.name = "ClientCodedError";
    this.code = code;
    this.cause = cause;
    this.context = context;
  }
}

export const isClientCodedError = (error: unknown): error is ClientCodedError =>
  error instanceof ClientCodedError && parseClientErrorCode(error.code) !== null;

export const parseProviderErrorCode = (value: unknown): ProviderErrorCode | null => {
  if (typeof value !== "string" || !includesValue(PROVIDER_ERROR_CODE_VALUES, value)) {
    return null;
  }
  return value;
};

const parseExternalApiErrorCode = (value: unknown): ExternalApiErrorCode | null => {
  if (typeof value !== "string" || !includesValue(EXTERNAL_API_ERROR_CODE_VALUES, value)) {
    return null;
  }
  return value;
};

export const parseProviderOrExternalApiErrorCode = (value: unknown): ProviderErrorCode | ExternalApiErrorCode | null =>
  parseProviderErrorCode(value) ?? parseExternalApiErrorCode(value);

export type ErrorSource = "api" | "workflow" | "stream" | "client";

export type OperationErrorCode = ErrorCode | ClientErrorCode;

const isOperationErrorCode = (value: unknown): value is OperationErrorCode =>
  parseErrorCode(value) !== null || parseClientErrorCode(value) !== null;

/**
 * Frontend-owned error thrown by production code that carries a recognized
 * ErrorCode/ClientErrorCode plus a caller-chosen, dynamic message that is
 * safe to show verbatim (e.g. "Failed to parse JSON file: <parser message>").
 * Unlike ClientCodedError, the text is not restricted to a closed, translated
 * set - the throw site is asserting the exact string is already safe for
 * display, not deriving it from a raw upstream error/response. Never wrap an
 * unvetted upstream message (server body, third-party SDK payload) as
 * safeDetail without stripping anything that must stay internal-only. See
 * docs/frontend/architecture/notifications.md.
 */
export class ClientDetailedError extends Error {
  readonly code: OperationErrorCode;
  readonly safeDetail: string;

  constructor(code: OperationErrorCode, safeDetail: string) {
    super(safeDetail);
    this.name = "ClientDetailedError";
    this.code = code;
    this.safeDetail = safeDetail;
  }
}

export const isClientDetailedError = (error: unknown): error is ClientDetailedError =>
  error instanceof ClientDetailedError && isOperationErrorCode(error.code) && typeof error.safeDetail === "string";

/** Format Zod validation issues as safe, field-aware detail for client errors. */
export const formatZodIssuesForSafeDetail = (issues: z.ZodError["issues"]): string =>
  issues.map((issue) => `'${issue.path.join(".") || "<root>"}': ${issue.message}`).join("\n");

export interface OperationError {
  source: ErrorSource;
  code?: OperationErrorCode;
  message: string;
  detail?: string | null;
  safeDetail?: string;
  context?: Record<string, unknown> | null;
  retryable: boolean;
  cause?: unknown;
  errorId?: ErrorId;
  requestCorrelationId?: RequestCorrelationId | null;
  actionId?: ActionId | null;
  sessionId?: SessionId | null;
  timestamp?: string | null;
  debug?: ErrorDebugDetails | null;
}
