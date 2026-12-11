import { describe, expect, it } from "vitest";
import { CsrfCookieLostError, CsrfCookieNotStoredError } from "@/lib/csrfPreparation";
import { AUTH_ERROR_CODE } from "@/types/api/contracts.gen";
import { isDefiniteAuthFailure, normalizeApiError, shouldRetryApiError } from "./apiError";

const validErrorResponse = (overrides: Record<string, unknown> = {}) => ({
  detail: "Request failed.",
  error_id: "11111111-1111-4111-8111-111111111111",
  error_code: "error.auth.tokenMissing",
  category: "auth",
  workflow_error_policy: null,
  ...overrides,
});

describe("apiError", () => {
  it("classifies auth ErrorResponse codes as definite auth failures", () => {
    const error = validErrorResponse({ detail: "missing token", timestamp: "2026-06-16T00:00:00Z" });

    expect(isDefiniteAuthFailure(error)).toBe(true);
    expect(shouldRetryApiError(error)).toBe(false);
  });

  it("classifies transient transport and server failures", () => {
    expect(normalizeApiError(new TypeError("Failed to fetch")).kind).toBe("transient");
    expect(normalizeApiError({ status: 503 }).kind).toBe("transient");
    expect(normalizeApiError({ status: 429 }).kind).toBe("transient");
  });

  it("treats csrf token missing as transient", () => {
    expect(
      normalizeApiError(
        validErrorResponse({
          detail: "csrf missing",
          error_code: "error.auth.csrfTokenMissing",
          timestamp: "2026-06-16T00:00:00Z",
        }),
      ).kind,
    ).toBe("transient");
  });

  it("treats csrf token missing with 403 status as transient", () => {
    expect(
      normalizeApiError(
        validErrorResponse({
          detail: "csrf missing",
          error_code: "error.auth.csrfTokenMissing",
          timestamp: "2026-06-16T00:00:00Z",
          status: 403,
        }),
      ).kind,
    ).toBe("transient");

    expect(
      normalizeApiError(
        validErrorResponse({
          detail: "csrf missing",
          error_code: "error.auth.csrfTokenMissing",
          timestamp: "2026-06-16T00:00:00Z",
          context: { status_code: 403 },
        }),
      ).kind,
    ).toBe("transient");
  });

  it("keeps status-only 403 as a definite auth failure", () => {
    expect(normalizeApiError({ status: 403 }).kind).toBe("definite-auth");
  });

  it("uses the generic fallback for an incomplete error-shaped object", () => {
    const malformed = validErrorResponse({ error_id: undefined });

    const normalized = normalizeApiError(malformed);

    expect(normalized.errorResponse).toBeNull();
    expect(normalized.code).toBeNull();
    expect(normalized.kind).toBe("unknown");
  });

  it("counts only a cookie not stored after the CSRF GET as CSRF_TOKEN_MISSING", () => {
    expect(normalizeApiError(new CsrfCookieNotStoredError())).toMatchObject({
      code: AUTH_ERROR_CODE.CSRF_TOKEN_MISSING,
      kind: "transient",
    });
    expect(normalizeApiError(new CsrfCookieLostError())).toMatchObject({ code: null, kind: "transient" });
  });
});
