import { describe, expect, it } from "vitest";
import { StreamingError } from "@/features/chat/streaming/chatStream.errors";
import { normalizeError } from "@/features/notifications/useApiErrorHandler";
import { buildErrorId } from "@/test/utils/semantic-type-builders";
import { CHAT_ERROR_CODE, EXTERNAL_API_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ErrorResponse } from "@/types/api/types.gen";
import { CLIENT_ERROR_CODE, ClientCodedError, ClientDetailedError, isClientDetailedError } from "@/types/errors";

const t = (key: string) => key;

const errorResponse = (overrides: Partial<ErrorResponse> = {}): ErrorResponse => ({
  detail: "System message must be at the beginning.",
  error_code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
  category: "externalApi",
  workflow_error_policy: null,
  timestamp: "2026-01-01T00:00:00Z",
  ...overrides,
  error_id: overrides.error_id ?? buildErrorId(),
});

describe("normalizeError", () => {
  describe("ErrorResponse (source: api)", () => {
    it("maps error_code and context from ErrorResponse", () => {
      const error = errorResponse({
        error_code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
        category: "externalApi",
        detail: "Bad request",
        context: { status_code: 400, error_type: "invalid_request_error" },
      });
      const result = normalizeError(error, "default", t);
      expect(result.source).toBe("api");
      expect(result.code).toBe(EXTERNAL_API_ERROR_CODE.OPENAI_ERROR);
      expect(result.context).toEqual({ status_code: 400, error_type: "invalid_request_error" });
    });

    it("uses the generic fallback for an incomplete ErrorResponse-shaped object", () => {
      const malformed = { ...errorResponse(), error_id: undefined };

      expect(normalizeError(malformed, "default", t)).toMatchObject({
        source: "client",
        message: "System message must be at the beginning.",
        retryable: false,
      });
    });
  });

  describe("StreamingError (source: api)", () => {
    it("normalizes the validated backend response like an HTTP error", () => {
      const err = new StreamingError(
        errorResponse({ context: { status_code: 400, error_type: "invalid_request_error" } }),
      );
      const result = normalizeError(err, "default", t);
      expect(result).toMatchObject({
        source: "api",
        code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
        message: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
        detail: "System message must be at the beginning.",
        context: { status_code: 400, error_type: "invalid_request_error" },
      });
    });

    it("handles StreamingError with null context", () => {
      const err = new StreamingError(errorResponse({ detail: "Model unavailable", context: null }));
      const result = normalizeError(err, "default", t);
      expect(result.message).toBe(EXTERNAL_API_ERROR_CODE.OPENAI_ERROR);
      expect(result.detail).toBe("Model unavailable");
      expect(result.context).toBeNull();
    });

    it("keeps provider detail out of the translated operation reason", () => {
      const err = new StreamingError(errorResponse({ detail: "provider detail" }));
      const result = normalizeError(err, "default", t);
      expect(result.message).toBe(EXTERNAL_API_ERROR_CODE.OPENAI_ERROR);
      expect(result.detail).toBe("provider detail");
    });
  });

  describe("ClientCodedError (source: client)", () => {
    it("translates the recognized client code as a safe message", () => {
      const err = new ClientCodedError(
        CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
        new Error("raw-internal-cause"),
      );
      const result = normalizeError(err, "default", t);
      expect(result.source).toBe("client");
      expect(result.code).toBe(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT);
      expect(result.message).toBe(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT);
    });

    it("redacts the diagnostic context before placing it on the operation error", () => {
      const err = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT, undefined, {
        token_count: 3,
        authorization: 1,
        safe: true,
      });

      expect(normalizeError(err, "default", t)).toMatchObject({
        source: "client",
        code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
        context: {
          token_count: "[redacted]",
          authorization: "[redacted]",
          safe: true,
        },
      });
    });

    it("does not surface the raw cause in message/detail/context", () => {
      const err = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_INVALID_RESPONSE, "raw-internal-cause");
      const result = normalizeError(err, "default", t);
      expect(result.detail).toBeUndefined();
      expect(result.context).toBeUndefined();
      expect(JSON.stringify({ message: result.message, detail: result.detail, context: result.context })).not.toContain(
        "raw-internal-cause",
      );
    });

    it("does not treat a forged object with a matching code field as a trusted client error", () => {
      const forged = { code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT, message: "forged-message" };
      const result = normalizeError(forged, "default", t);
      expect(result.source).toBe("client");
      expect(result.code).toBeUndefined();
      expect(result.message).toBe("forged-message");
    });
  });

  describe("ClientDetailedError (source: client)", () => {
    it("carries the dynamic safeDetail alongside the translated code", () => {
      const err = new ClientDetailedError(
        CHAT_ERROR_CODE.IMPORT_PARSE_ERROR,
        "Failed to parse JSON file: SyntaxError: Unexpected token } in JSON at position 42",
      );
      const result = normalizeError(err, "default", t);
      expect(result.source).toBe("client");
      expect(result.code).toBe(CHAT_ERROR_CODE.IMPORT_PARSE_ERROR);
      expect(result.message).toBe(CHAT_ERROR_CODE.IMPORT_PARSE_ERROR);
      expect(result.detail).toBe("Failed to parse JSON file: SyntaxError: Unexpected token } in JSON at position 42");
    });

    it("marks only chat request validation details for activity log transport", () => {
      const err = new ClientDetailedError(
        CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
        "'chat_template_kwargs.custom_option': invalid provider option",
      );

      expect(normalizeError(err, "default", t)).toMatchObject({
        source: "client",
        code: CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
        message: CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION,
        safeDetail: "'chat_template_kwargs.custom_option': invalid provider option",
      });
    });

    it("rejects an instance with an unrecognized code or non-string detail", () => {
      const invalidCode = new ClientDetailedError(CHAT_ERROR_CODE.IMPORT_PARSE_ERROR, "safe detail");
      Object.defineProperty(invalidCode, "code", { value: "error.client.notRecognized" });
      const invalidDetail = new ClientDetailedError(CHAT_ERROR_CODE.IMPORT_PARSE_ERROR, "safe detail");
      Object.defineProperty(invalidDetail, "safeDetail", { value: { internal: true } });

      expect(isClientDetailedError(invalidCode)).toBe(false);
      expect(isClientDetailedError(invalidDetail)).toBe(false);
      expect(normalizeError(invalidCode, "default", t)).toMatchObject({
        source: "client",
        message: "safe detail",
        retryable: false,
      });
      expect(normalizeError(invalidCode, "default", t).code).toBeUndefined();
      expect(normalizeError(invalidDetail, "default", t).detail).toBeUndefined();
    });
  });

  describe("generic object error (source: client)", () => {
    it("extracts message from object with message field", () => {
      const result = normalizeError({ message: "something failed" }, "default", t);
      expect(result.source).toBe("client");
      expect(result.message).toBe("something failed");
    });

    it("extracts context from object with context field", () => {
      const result = normalizeError({ message: "failed", context: { status_code: 500 } }, "default", t);
      expect(result.context).toEqual({ status_code: 500 });
    });

    it("extracts message from object with detail field", () => {
      const result = normalizeError({ detail: "validation failed" }, "default", t);
      expect(result.message).toBe("validation failed");
    });

    it("returns null context when no context field", () => {
      const result = normalizeError({ message: "err" }, "default", t);
      expect(result.context).toBeNull();
    });
  });

  describe("string error (source: client)", () => {
    it("uses string directly as message", () => {
      const result = normalizeError("plain string error", "default", t);
      expect(result.source).toBe("client");
      expect(result.message).toBe("plain string error");
    });
  });

  describe("unknown error (source: client)", () => {
    it("falls back to defaultMessage", () => {
      const result = normalizeError(42, "fallback message", t);
      expect(result.source).toBe("client");
      expect(result.message).toBe("fallback message");
    });
  });
});
