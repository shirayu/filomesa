import { describe, expect, it } from "vitest";
import { isErrorResponse, parseErrorResponse } from "./errorResponse";

const VALID_ERROR_RESPONSE = {
  detail: "The provider rejected the request.",
  error_id: "11111111-1111-4111-8111-111111111111",
  request_correlation_id: "22222222-2222-4222-8222-222222222222",
  action_id: "33333333-3333-4333-8333-333333333333",
  session_id: "44444444-4444-4444-8444-444444444444",
  error_code: "error.externalApi.openaiError",
  category: "externalApi",
  context: { provider_status: 400, provider_code: "invalid_request" },
  workflow_error_policy: null,
  timestamp: "2026-01-01T00:00:00Z",
  expected_version: null,
  upgrade_required: false,
  debug: {
    exception_type: "ProviderError",
    message: "provider rejected request",
    stack: null,
    source_location: "provider.py:42",
    operation: "chat.completion",
    resource_identity: "model:test",
    provider_status: 400,
    provider_code: "invalid_request",
    validation_path: ["messages", "0"],
    stream_phase: null,
  },
} as const;

describe("ErrorResponse runtime parser", () => {
  it("returns the generated schema result for a complete response", () => {
    expect(parseErrorResponse(VALID_ERROR_RESPONSE)).toEqual(VALID_ERROR_RESPONSE);
    expect(isErrorResponse(VALID_ERROR_RESPONSE)).toBe(true);
  });

  it.each(["error_id", "detail", "workflow_error_policy"])("rejects a response missing %s", (field) => {
    const malformed: Record<string, unknown> = { ...VALID_ERROR_RESPONSE };
    delete malformed[field];

    expect(parseErrorResponse(malformed)).toBeNull();
    expect(isErrorResponse(malformed)).toBe(false);
  });

  it("rejects a response with an invalid nullable field", () => {
    const malformed = { ...VALID_ERROR_RESPONSE, detail: 42 };

    expect(parseErrorResponse(malformed)).toBeNull();
    expect(isErrorResponse(malformed)).toBe(false);
  });
});
