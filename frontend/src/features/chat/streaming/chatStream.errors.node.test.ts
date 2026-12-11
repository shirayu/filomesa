import { describe, expect, it } from "vitest";
import { buildErrorId } from "@/test/utils/semantic-type-builders";
import { CHAT_ERROR_CODE, EXTERNAL_API_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ErrorResponse } from "@/types/api/types.gen";
import { extractStreamingError, StreamingError, StreamingProtocolError } from "./chatStream.errors";

const errorResponse = (overrides: Partial<ErrorResponse> = {}): ErrorResponse => ({
  detail: "boom",
  error_code: CHAT_ERROR_CODE.GENERAL,
  category: "chat",
  workflow_error_policy: null,
  timestamp: "2026-01-01T00:00:00Z",
  upgrade_required: false,
  ...overrides,
  error_id: overrides.error_id ?? buildErrorId(),
});

describe("StreamingError", () => {
  it("sets name, message, and the validated backend response", () => {
    const response = errorResponse({ context: { status_code: 400 } });
    const err = new StreamingError(response);
    expect(err.name).toBe("StreamingError");
    expect(err.message).toBe("boom");
    expect(err.response).toEqual(response);
  });

  it("rejects an incomplete response before entering the trusted path", () => {
    expect(() => new StreamingError({ ...errorResponse(), error_id: undefined })).toThrow(TypeError);
  });
});

describe("extractStreamingError", () => {
  it("returns null for non-error chunks", () => {
    expect(extractStreamingError({ choices: [] })).toBeNull();
    expect(extractStreamingError(null)).toBeNull();
    expect(extractStreamingError("string")).toBeNull();
  });

  it("throws a protocol error for a malformed backend error object", () => {
    expect(() => extractStreamingError({ error: "unexpected" })).toThrow(StreamingProtocolError);
  });

  it("extracts the generated error response and context from the error object", () => {
    const err = extractStreamingError({
      error: {
        detail: "System message must be at the beginning.",
        error_id: buildErrorId(),
        error_code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
        category: "externalApi",
        workflow_error_policy: null,
        timestamp: "2026-01-01T00:00:00Z",
        context: { status_code: 400, error_type: "invalid_request_error" },
        type: "api_error",
      },
    });
    expect(err?.message).toBe("System message must be at the beginning.");
    expect(err?.response.error_code).toBe(EXTERNAL_API_ERROR_CODE.OPENAI_ERROR);
    expect(err?.response.context).toEqual({ status_code: 400, error_type: "invalid_request_error" });
  });

  it("rejects malformed context instead of retaining unvalidated fields", () => {
    expect(() => extractStreamingError({ error: { ...errorResponse(), context: [1, 2] } })).toThrow(
      StreamingProtocolError,
    );
  });

  it.each([
    { label: "missing type", error: errorResponse() },
    { label: "unknown type", error: { ...errorResponse(), type: "unknown" } },
  ])("rejects SSE errors with $label", ({ error }) => {
    expect(() => extractStreamingError({ error })).toThrow(StreamingProtocolError);
  });
});
