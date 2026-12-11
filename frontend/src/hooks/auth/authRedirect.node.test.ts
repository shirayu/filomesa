import { describe, expect, it } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { isSafeInternalRedirect } from "./authRedirect";

describe("isSafeInternalRedirect", () => {
  it.each([
    ["/protected", "/protected"],
    ["/protected with query and hash", "/protected?tab=x#section"],
    [ROUTES.ROOT, ROUTES.ROOT],
  ])("accepts internal target: %s", (_label, target) => {
    expect(isSafeInternalRedirect(target)).toBe(true);
  });

  it.each([
    ["undefined", undefined],
    ["empty string", ""],
    ["protocol-relative URL", "//evil.example.com/phish"],
    ["absolute external URL", "https://evil.example.com/phish"],
    ["scheme-prefixed URL", "javascript:alert(1)"],
    ["relative path without leading slash", "protected"],
    [ROUTES.LOGIN, ROUTES.LOGIN],
    [`${ROUTES.LOGIN} with query`, `${ROUTES.LOGIN}?foo=bar`],
    [`${ROUTES.LOGIN} with hash`, `${ROUTES.LOGIN}#section`],
  ])("rejects unsafe target: %s", (_label, target) => {
    expect(isSafeInternalRedirect(target)).toBe(false);
  });
});
