import { describe, expect, it } from "vitest";
import { toStepAttemptFailure } from "./runtime.retry";

describe("toStepAttemptFailure", () => {
  it("fails closed when an external retry payload has wrong field types", () => {
    const error = new Error("provider failure");

    expect(
      toStepAttemptFailure({
        error,
        attempt: "1",
        duration_ms: 10,
        retriable: true,
        retry_exhausted: false,
      }),
    ).toMatchObject({
      error: expect.objectContaining({ attempt: "1" }),
      attempt: 1,
      duration_ms: 0,
      retriable: false,
      retry_exhausted: false,
    });
  });

  it("parses a complete retry failure payload", () => {
    const error = new Error("provider failure");

    expect(
      toStepAttemptFailure({
        error,
        attempt: 2,
        duration_ms: 10,
        retriable: true,
        retry_exhausted: false,
      }),
    ).toMatchObject({
      error,
      attempt: 2,
      duration_ms: 10,
      retriable: true,
      retry_exhausted: false,
    });
  });
});
