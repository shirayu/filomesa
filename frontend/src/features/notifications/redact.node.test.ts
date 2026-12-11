import { describe, expect, it } from "vitest";
import { redactClientContext } from "./redact";

describe("redactClientContext", () => {
  it("redacts sensitive keys and truncates long strings", () => {
    const context = {
      authorization: "Bearer secret-token",
      safe: "x".repeat(210),
    } as const satisfies Readonly<Record<string, unknown>>;

    expect(redactClientContext(context)).toEqual({
      authorization: "[redacted]",
      safe: `${"x".repeat(200)}... [truncated]`,
    });
  });
});
