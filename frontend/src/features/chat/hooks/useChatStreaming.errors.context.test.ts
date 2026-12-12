import { describe, expect, it } from "vitest";
import { StreamingError } from "@/features/chat/streaming/chatStream.errors";
import { adaptOperationError } from "@/features/notifications/adaptOperationError";
import { buildErrorId } from "@/test/utils/semantic-type-builders";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import { toStreamOperationError } from "./useChatStreaming.errors";

describe("toStreamOperationError context overflow diagnostics", () => {
  const project = (context: Record<string, unknown>) => {
    const error = new StreamingError({
      detail: "prompt too long",
      error_id: buildErrorId(),
      error_code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED,
      category: "chat",
      workflow_error_policy: null,
      context,
      timestamp: "2026-01-01T00:00:00Z",
    });
    return toStreamOperationError(
      error,
      (key) => key,
      () => ({ source: "api" as const, code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED, message: "m", retryable: false }),
    ).context;
  };

  it.each(["not_found", 404])("keeps valid provider code %s", (providerCode) => {
    expect(project({ provider_code: providerCode })).toEqual({ provider_code: providerCode });
  });

  it("drops a fractional provider code and preserves the status", () => {
    expect(project({ status_code: 400, provider_code: 1.5 })).toEqual({ status_code: 400 });
  });

  it("keeps a valid prompt length and context limit pair", () => {
    expect(project({ status_code: 400, prompt_length: 5120, context_limit: 4096, request_body: "x" })).toEqual({
      status_code: 400,
      prompt_length: 5120,
      context_limit: 4096,
    });
  });

  it.each([
    ["null", null],
    ["string", "4096"],
    ["fraction", 4096.5],
    ["zero", 0],
    ["negative", -1],
  ])("drops both numbers when one is %s but keeps other valid diagnostics", (_name, invalid) => {
    const withInvalidLimit = { status_code: 400, prompt_length: 5120, context_limit: invalid };
    const withInvalidPrompt = { status_code: 400, prompt_length: invalid, context_limit: 4096 };

    expect(project(withInvalidLimit)).toEqual({ status_code: 400 });
    expect(project(withInvalidPrompt)).toEqual({ status_code: 400 });
  });
});

describe("context overflow diagnostics reach notification history details", () => {
  it("keeps both numbers and excludes unknown keys in the notification details", () => {
    const error = new StreamingError({
      detail: "prompt too long",
      error_id: buildErrorId(),
      error_code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED,
      category: "chat",
      workflow_error_policy: null,
      context: { status_code: 400, prompt_length: 5120, context_limit: 4096, request_body: "private prompt" },
      timestamp: "2026-01-01T00:00:00Z",
    });
    const operationError = toStreamOperationError(
      error,
      (key) => key,
      () => ({ source: "api" as const, code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED, message: "m", retryable: false }),
    );

    const notification = adaptOperationError(operationError, {
      source: "chat",
      operationMessage: "Failed to send message.",
      translateClientErrorCode: (code) => code,
    });

    expect(notification.details?.context).toEqual({ status_code: 400, prompt_length: 5120, context_limit: 4096 });
    expect(JSON.stringify(notification)).not.toContain("private prompt");
  });
});

describe("toStreamOperationError context overflow diagnostics when a value is absent", () => {
  it.each(["prompt_length", "context_limit"])("drops the remaining number when %s is absent", (absent) => {
    const context: Record<string, unknown> = { status_code: 400, prompt_length: 5120, context_limit: 4096 };
    delete context[absent];
    const error = new StreamingError({
      detail: "prompt too long",
      error_id: buildErrorId(),
      error_code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED,
      category: "chat",
      workflow_error_policy: null,
      context,
      timestamp: "2026-01-01T00:00:00Z",
    });

    const projected = toStreamOperationError(
      error,
      (key) => key,
      () => ({ source: "api" as const, code: CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED, message: "m", retryable: false }),
    );

    expect(projected.context).toEqual({ status_code: 400 });
  });
});
