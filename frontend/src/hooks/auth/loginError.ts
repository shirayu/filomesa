import { AUTH_ERROR_CODE, type AuthErrorCode } from "@/types/api/contracts.gen";
import type { ErrorResponse } from "@/types/api/types.gen";
import { parseErrorResponse } from "@/types/errorResponse";
import { CLIENT_ERROR_CODE, isBackendResponseError } from "@/types/errors";

type LoginClientErrorCode =
  | typeof CLIENT_ERROR_CODE.LOGIN_TIMEOUT
  | typeof CLIENT_ERROR_CODE.LOGIN_NETWORK
  | typeof CLIENT_ERROR_CODE.LOGIN_UNKNOWN;

export type LoginErrorCode = AuthErrorCode | LoginClientErrorCode;

export interface LoginError {
  readonly code: LoginErrorCode;
}

const isAuthErrorCode = (value: ErrorResponse["error_code"]): value is AuthErrorCode =>
  Object.values(AUTH_ERROR_CODE).some((authErrorCode) => authErrorCode === value);

const isRecord = (value: unknown): value is Record<string, unknown> => value !== null && typeof value === "object";

const isAbortError = (error: unknown): boolean => isRecord(error) && error.name === "AbortError";

const isDomException = (error: unknown): error is DOMException =>
  typeof DOMException !== "undefined" && error instanceof DOMException;

const hasResponseShape = (error: unknown): boolean => {
  if (!isRecord(error)) {
    return false;
  }

  return ["detail", "error_id", "error_code", "category", "workflow_error_policy", "context", "debug"].some(
    (field) => field in error,
  );
};

const getErrorResponse = (error: unknown): ErrorResponse | null => {
  if (isBackendResponseError(error)) {
    return error.response;
  }

  return parseErrorResponse(error);
};

const fromResponse = (response: ErrorResponse): LoginError => ({
  code: isAuthErrorCode(response.error_code) ? response.error_code : AUTH_ERROR_CODE.LOGIN_RESPONSE_INVALID,
});

export const normalizeLoginError = (error: unknown): LoginError => {
  const response = getErrorResponse(error);
  if (response) {
    return fromResponse(response);
  }

  if (hasResponseShape(error)) {
    return { code: AUTH_ERROR_CODE.LOGIN_RESPONSE_INVALID };
  }

  if (isAbortError(error)) {
    return { code: CLIENT_ERROR_CODE.LOGIN_TIMEOUT };
  }

  if (error instanceof TypeError || isDomException(error)) {
    return { code: CLIENT_ERROR_CODE.LOGIN_NETWORK };
  }

  return { code: CLIENT_ERROR_CODE.LOGIN_UNKNOWN };
};
