import { describe, expect, it } from "vitest";
import type { OperationError } from "@/types/errors";
import { resolveChatOperationMessage } from "./useChatOperationFailureReporter";

const identityT = (key: string) => key;

const failure = (overrides: Partial<OperationError>): OperationError => ({
  source: "api",
  message: "failed",
  retryable: false,
  ...overrides,
});

describe("resolveChatOperationMessage", () => {
  it.each([
    ["context overflow", { code: "error.chat.contextSizeExceeded" as const }, "chat.failure.contextSizeExceeded"],
    ["another backend code", { code: "error.chat.modelUnavailable" as const }, "chat.failure.sendFailed"],
    ["no error code", {}, "chat.failure.sendFailed"],
    [
      "workflow failure even with the overflow code",
      { source: "workflow" as const, code: "error.chat.contextSizeExceeded" as const },
      "chat.failure.workflowFailed",
    ],
  ])("selects the fixed message for %s", (_name, overrides, expected) => {
    expect(resolveChatOperationMessage(failure(overrides), identityT)).toBe(expected);
  });

  it("never puts upstream detail or context into the message", () => {
    const message = resolveChatOperationMessage(
      failure({
        code: "error.chat.contextSizeExceeded",
        detail: "UPSTREAM-DETAIL",
        context: { input_tokens: 4242 },
      }),
      identityT,
    );
    expect(message).not.toContain("UPSTREAM-DETAIL");
    expect(message).not.toContain("4242");
  });
});
