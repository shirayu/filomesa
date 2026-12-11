import { describe, expect, it } from "vitest";
import { isSessionGoneError } from "./sessionReadError";

const validErrorResponse = (overrides: Record<string, unknown> = {}) => ({
  detail: "Request failed.",
  error_id: "11111111-1111-4111-8111-111111111111",
  error_code: "error.chat.sessionNotFound",
  category: "chat",
  workflow_error_policy: null,
  ...overrides,
});

describe("isSessionGoneError", () => {
  it("treats a 404 status as a session-gone error", () => {
    expect(isSessionGoneError({ status: 404 })).toBe(true);
  });

  it("treats SESSION_NOT_FOUND as a session-gone error", () => {
    expect(isSessionGoneError(validErrorResponse({ error_code: "error.chat.sessionNotFound" }))).toBe(true);
  });

  it("does not treat an unrelated 403 status as a session-gone error", () => {
    expect(isSessionGoneError({ status: 403 })).toBe(false);
    expect(isSessionGoneError(validErrorResponse({ error_code: "error.auth.csrfTokenMissing", status: 403 }))).toBe(
      false,
    );
  });

  it("does not treat unrelated errors as session-gone", () => {
    expect(isSessionGoneError(validErrorResponse({ error_code: "error.chat.general", status: 500 }))).toBe(false);
  });
});
