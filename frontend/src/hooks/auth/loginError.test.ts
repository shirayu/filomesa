import { describe, expect, it } from "vitest";
import { BackendResponseError } from "@/types/errors";
import { normalizeLoginError } from "./loginError";

const validErrorResponse = (errorCode: string, category: string) => ({
  detail: "backend-secret-detail",
  error_id: "11111111-1111-4111-8111-111111111111",
  error_code: errorCode,
  category,
  workflow_error_policy: null,
});

describe("normalizeLoginError", () => {
  it.each([
    [new DOMException("request aborted", "AbortError"), "error.client.auth.loginTimeout"],
    [Object.assign(new Error("request aborted"), { name: "AbortError" }), "error.client.auth.loginTimeout"],
    [new TypeError("Failed to fetch: network-secret"), "error.client.auth.loginNetwork"],
    [new DOMException("connection lost", "NetworkError"), "error.client.auth.loginNetwork"],
    [new Error("unexpected-secret"), "error.client.auth.loginUnknown"],
    ["unexpected-string-secret", "error.client.auth.loginUnknown"],
    [42, "error.client.auth.loginUnknown"],
    [{ unexpected: "object-secret" }, "error.client.auth.loginUnknown"],
  ])("projects client failure %p to the closed code", (error, expectedCode) => {
    expect(normalizeLoginError(error)).toEqual({ code: expectedCode });
  });

  it("preserves a generated auth error code without carrying response data", () => {
    const normalized = normalizeLoginError(validErrorResponse("error.auth.invalidCredentials", "auth"));

    expect(normalized).toEqual({ code: "error.auth.invalidCredentials" });
    expect(normalized).not.toHaveProperty("detail");
    expect(normalized).not.toHaveProperty("context");
    expect(normalized).not.toHaveProperty("cause");
  });

  it("preserves the auth code from a BackendResponseError response", () => {
    const error = new BackendResponseError(validErrorResponse("error.auth.userInactive", "auth"));

    expect(normalizeLoginError(error)).toEqual({ code: "error.auth.userInactive" });
  });

  it.each([
    validErrorResponse("error.chat.general", "chat"),
    validErrorResponse("error.validation.requestValidation", "validation"),
    { detail: "incomplete-response-secret", error_code: "error.auth.invalidCredentials" },
    { detail: [{ loc: ["body", "password"], msg: "validation-secret", type: "value_error" }] },
  ])("projects an invalid or unusable auth response %p to loginResponseInvalid", (error) => {
    expect(normalizeLoginError(error)).toEqual({ code: "error.auth.loginResponseInvalid" });
  });
});
