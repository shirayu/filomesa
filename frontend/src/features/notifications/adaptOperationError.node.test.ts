import { describe, expect, it } from "vitest";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import {
  CLIENT_ERROR_CODE,
  ClientCodedError,
  ClientDetailedError,
  type ClientErrorCode,
  type OperationError,
} from "@/types/errors";
import { adaptOperationError, resolveOperationMessage } from "./adaptOperationError";
import { normalizeError } from "./useApiErrorHandler";

const CLIENT_REASON_FIXTURE: Record<ClientErrorCode, string> = {
  [CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED]: "Add a message before generating a title.",
  [CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT]: "The title generator did not return a title. Please try again.",
  [CLIENT_ERROR_CODE.TITLE_GENERATION_INVALID_RESPONSE]:
    "The title generator returned an unexpected response. Please try again.",
  [CLIENT_ERROR_CODE.TITLE_GENERATION_NO_VALID_CANDIDATES]:
    "None of the generated titles were usable. Please try again.",
  [CLIENT_ERROR_CODE.MEDIA_DELETE_EMPTY_RESPONSE]: "Media deletion returned an empty response. Please try again.",
  [CLIENT_ERROR_CODE.MEDIA_CLEANUP_EMPTY_RESPONSE]: "Media cleanup returned an empty response. Please try again.",
  [CLIENT_ERROR_CODE.CHAT_SESSION_LIST_EMPTY_RESPONSE]: "The session list response was empty. Please try again.",
  [CLIENT_ERROR_CODE.SETTINGS_UPDATE_RESPONSE_MISSING]:
    "The server accepted the settings update but did not return the updated settings. Please try again.",
  [CLIENT_ERROR_CODE.SETTINGS_CATALOG_REFRESH_RESPONSE_MISSING]:
    "The server accepted the catalog refresh but did not return a result. Please try again.",
  [CLIENT_ERROR_CODE.WORKFLOW_CONDITION_INVALID]:
    "This event's condition is invalid. Fix the condition fields/operators and try again.",
  [CLIENT_ERROR_CODE.WORKFLOW_EXECUTION_SAVE_UNSUPPORTED]:
    "This execution log entry uses a trigger or step type that cannot be saved yet. Please try again after the app is updated.",
  [CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION]:
    "The chat request has invalid settings. Review the field details and try again.",
  [CLIENT_ERROR_CODE.LOGIN_TIMEOUT]: "Login timed out. Please try again.",
  [CLIENT_ERROR_CODE.LOGIN_NETWORK]: "Unable to connect. Check your connection and try again.",
  [CLIENT_ERROR_CODE.LOGIN_UNKNOWN]: "Login failed unexpectedly. Please try again.",
};

const translateClientErrorCode = (code: ClientErrorCode): string => CLIENT_REASON_FIXTURE[code];

const adaptOptions = {
  source: "chat" as const,
  operationMessage: "Couldn't generate a title.",
  translateClientErrorCode,
};

const VALID_BACKEND_ERROR_RESPONSE = {
  detail: "The provider rejected the request.",
  error_id: "11111111-1111-4111-8111-111111111111",
  request_correlation_id: "22222222-2222-4222-8222-222222222222",
  action_id: "33333333-3333-4333-8333-333333333333",
  session_id: "44444444-4444-4444-8444-444444444444",
  error_code: CHAT_ERROR_CODE.SESSION_NOT_FOUND,
  category: "chat",
  context: { status_code: 404, provider_code: "not_found" },
  workflow_error_policy: null,
  timestamp: "2026-01-01T00:00:00Z",
  expected_version: 1,
  upgrade_required: true,
  debug: {
    exception_type: "ProviderError",
    message: "provider rejected request",
    stack: "trace",
    source_location: "provider.py:42",
    operation: "chat.completion",
    resource_identity: "model:test",
    provider_status: 404,
    provider_code: "not_found",
    validation_path: ["messages"],
    stream_phase: "request",
  },
} as const;

describe("adaptOperationError", () => {
  it("keeps chat request safe detail out of operation notifications", () => {
    const cause = new ClientDetailedError(
      CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
      "'chat_template_kwargs.custom_option': invalid provider option",
    );
    const error: OperationError = {
      source: "client",
      code: CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
      message: CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
      detail: cause.safeDetail,
      safeDetail: cause.safeDetail,
      retryable: false,
      cause,
    };

    expect(
      adaptOperationError(error, {
        source: "chat",
        operationMessage: "Failed to send the message.",
        translateClientErrorCode,
      }),
    ).not.toHaveProperty("details");
  });

  it("maps only the explicit notification fields from a validated ErrorResponse", () => {
    const operationError = normalizeError(VALID_BACKEND_ERROR_RESPONSE, "Request failed.", (key) => key);

    const notification = adaptOperationError(operationError, {
      source: "chat",
      operationMessage: "Failed to send the message.",
      translateClientErrorCode,
    });

    expect(notification).toEqual({
      kind: "operation-failure",
      level: "error",
      source: "chat",
      message: "Failed to send the message.",
      details: {
        detail: "The provider rejected the request.",
        context: { status_code: 404, provider_code: "not_found" },
      },
      error: {
        code: CHAT_ERROR_CODE.SESSION_NOT_FOUND,
        reason: CHAT_ERROR_CODE.SESSION_NOT_FOUND,
        retryable: false,
        errorId: "11111111-1111-4111-8111-111111111111",
        requestCorrelationId: "22222222-2222-4222-8222-222222222222",
        actionId: "33333333-3333-4333-8333-333333333333",
        sessionId: "44444444-4444-4444-8444-444444444444",
        timestamp: "2026-01-01T00:00:00Z",
        debug: VALID_BACKEND_ERROR_RESPONSE.debug,
      },
      dedupeKey: undefined,
    });
    expect(notification.error).not.toHaveProperty("category");
    expect(notification.error).not.toHaveProperty("workflowErrorPolicy");
    expect(notification.error).not.toHaveProperty("expectedVersion");
    expect(notification.error).not.toHaveProperty("upgradeRequired");
  });

  it("keeps backend reason/detail/context separate from the operation message", () => {
    const error: OperationError = {
      source: "api",
      code: CHAT_ERROR_CODE.SESSION_NOT_FOUND,
      message: "Session not found",
      detail: "The requested session no longer exists.",
      context: { status_code: 404 },
      retryable: false,
    };

    expect(
      adaptOperationError(error, {
        source: "chat",
        operationMessage: "Failed to open the conversation.",
        dedupeKey: "chat-open",
        translateClientErrorCode,
      }),
    ).toEqual({
      kind: "operation-failure",
      level: "error",
      source: "chat",
      message: "Failed to open the conversation.",
      details: { detail: "The requested session no longer exists.", context: { status_code: 404 } },
      error: {
        code: CHAT_ERROR_CODE.SESSION_NOT_FOUND,
        reason: "Session not found",
        retryable: false,
      },
      dedupeKey: "chat-open",
    });
  });

  it("keeps the recognized client code and its translated reason but not the raw cause", () => {
    const cause = new ClientCodedError(
      CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
      new Error("client-secret-cause"),
    );
    const error: OperationError = {
      source: "client",
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
      message: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
      retryable: false,
      cause,
    };

    const notification = adaptOperationError(error, {
      source: "chat",
      operationMessage: "Couldn't generate a title.",
      translateClientErrorCode,
    });

    expect(notification).toEqual({
      kind: "operation-failure",
      level: "error",
      source: "chat",
      message: "Couldn't generate a title.",
      error: {
        code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
        reason: CLIENT_REASON_FIXTURE[CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT],
        retryable: false,
      },
      dedupeKey: undefined,
    });
    expect(JSON.stringify(notification)).not.toContain("client-secret-cause");
  });

  it("redacts recognized client context at the history boundary without changing the toast message", () => {
    const code = CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT;
    const cause = new ClientCodedError(code, undefined, {
      safe: 2,
      token_count: 4,
      authorization: 1,
    });
    const error: OperationError = {
      source: "client",
      code,
      message: code,
      retryable: false,
      cause,
    };

    expect(adaptOperationError(error, adaptOptions)).toEqual({
      kind: "operation-failure",
      level: "error",
      source: "chat",
      message: "Couldn't generate a title.",
      details: {
        context: {
          safe: 2,
          token_count: "[redacted]",
          authorization: "[redacted]",
        },
      },
      error: {
        code,
        reason: CLIENT_REASON_FIXTURE[code],
        retryable: false,
      },
      dedupeKey: undefined,
    });
  });

  it("does not treat a client error with a code but an unrecognized/forged cause as trusted", () => {
    const error: OperationError = {
      source: "client",
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
      message: "forged-message",
      retryable: false,
      cause: { code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT },
    };

    const notification = adaptOperationError(error, {
      source: "chat",
      operationMessage: "Couldn't generate a title.",
      translateClientErrorCode,
    });

    expect(notification).toEqual({
      kind: "operation-failure",
      level: "error",
      source: "chat",
      message: "Couldn't generate a title.",
      error: { retryable: false },
      dedupeKey: undefined,
    });
    expect(JSON.stringify(notification)).not.toContain("forged-message");
  });

  it.each([
    new Error("client-secret-error"),
    "client-secret-string",
    { message: "client-secret-message", detail: "client-secret-detail", cause: "client-secret-cause" },
  ])("does not transport generic client error text into any operation event field", (cause) => {
    const error: OperationError = {
      source: "client",
      message: cause instanceof Error ? cause.message : String(cause),
      detail: "client-secret-detail",
      context: { cause, safe: "client-secret-context" },
      retryable: false,
      cause,
    };

    const notification = adaptOperationError(error, {
      source: "settings",
      operationMessage: "Failed to save settings.",
      translateClientErrorCode,
    });

    expect(notification).toEqual({
      kind: "operation-failure",
      level: "error",
      source: "settings",
      message: "Failed to save settings.",
      error: { retryable: false },
    });
    expect(JSON.stringify(notification)).not.toContain("client-secret");
  });

  it("fails closed when the operation code does not match the coded cause", () => {
    const error: OperationError = {
      source: "client",
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
      message: "forged-message",
      retryable: false,
      cause: new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_INVALID_RESPONSE),
    };

    const notification = adaptOperationError(error, adaptOptions);

    expect(notification.error).toEqual({ retryable: false });
    expect(JSON.stringify(notification)).not.toContain("forged-message");
  });

  it("derives the reason from the code instead of trusting the operation message", () => {
    const code = CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT;
    const error: OperationError = {
      source: "client",
      code,
      message: "raw-forged-message",
      retryable: false,
      cause: new ClientCodedError(code),
    };

    const notification = adaptOperationError(error, adaptOptions);

    expect(notification.error).toEqual({
      code,
      reason: CLIENT_REASON_FIXTURE[code],
      retryable: false,
    });
    expect(JSON.stringify(notification)).not.toContain("raw-forged-message");
  });
});

describe("resolveOperationMessage", () => {
  const fallbackMessage = "Couldn't generate a title.";

  it("returns the caller fallback for a recognized client code when not opted in", () => {
    const error = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT);

    expect(resolveOperationMessage(error, fallbackMessage, translateClientErrorCode)).toBe(fallbackMessage);
  });

  it("returns the code translation for a recognized client code when opted in", () => {
    const code = CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT;
    const error = new ClientCodedError(code);

    expect(resolveOperationMessage(error, fallbackMessage, translateClientErrorCode, "client-coded")).toBe(
      CLIENT_REASON_FIXTURE[code],
    );
  });

  it("returns the caller fallback for a backend ErrorResponse even when opted in", () => {
    const error = {
      error_code: CHAT_ERROR_CODE.SESSION_NOT_FOUND,
      category: "not_found",
      detail: "Session not found",
      context: null,
    };

    expect(resolveOperationMessage(error, fallbackMessage, translateClientErrorCode, "client-coded")).toBe(
      fallbackMessage,
    );
  });

  it("returns the caller fallback for a generic error even when opted in", () => {
    expect(
      resolveOperationMessage(
        new Error("client-secret-error"),
        fallbackMessage,
        translateClientErrorCode,
        "client-coded",
      ),
    ).toBe(fallbackMessage);
  });

  it("returns the caller fallback for a forged client-coded-shaped object even when opted in", () => {
    const forged = { code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT, name: "ClientCodedError" };

    expect(resolveOperationMessage(forged, fallbackMessage, translateClientErrorCode, "client-coded")).toBe(
      fallbackMessage,
    );
  });
});
