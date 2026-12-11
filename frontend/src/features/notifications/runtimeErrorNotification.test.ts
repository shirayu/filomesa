import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "@/lib/i18n";
import { createRuntimeErrorNotification, isBenignResizeObserverLoopError } from "./runtimeErrorNotification";

const t = i18n.getFixedT(null, "translation");

const VALID_ERROR_RESPONSE = {
  detail: "The provider rejected the request.",
  error_id: "11111111-1111-4111-8111-111111111111",
  request_correlation_id: "22222222-2222-4222-8222-222222222222",
  action_id: "33333333-3333-4333-8333-333333333333",
  session_id: "44444444-4444-4444-8444-444444444444",
  error_code: "error.externalApi.openaiError",
  category: "externalApi",
  context: { provider_status: 400 },
  workflow_error_policy: null,
  timestamp: "2026-01-01T00:00:00Z",
  expected_version: 1,
  upgrade_required: true,
  debug: { operation: "chat.completion", provider_status: 400 },
} as const;

describe("runtime error notification helpers", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("adapts a complete ErrorResponse as an API runtime notification", () => {
    const notification = createRuntimeErrorNotification(
      { kind: "unhandledrejection", reason: VALID_ERROR_RESPONSE, now: 30_000 },
      t,
    );

    expect(notification).toMatchObject({
      source: "api",
      message: t("error.externalApi.openaiError"),
      details: {
        detail: "The provider rejected the request.",
        context: { provider_status: 400 },
      },
      error: {
        code: "error.externalApi.openaiError",
        reason: t("error.externalApi.openaiError"),
        errorId: "11111111-1111-4111-8111-111111111111",
        requestCorrelationId: "22222222-2222-4222-8222-222222222222",
        actionId: "33333333-3333-4333-8333-333333333333",
        sessionId: "44444444-4444-4444-8444-444444444444",
        timestamp: "2026-01-01T00:00:00Z",
        debug: { operation: "chat.completion", provider_status: 400 },
      },
    });
    expect(notification.error).not.toHaveProperty("category");
    expect(notification.error).not.toHaveProperty("workflowErrorPolicy");
    expect(notification.error).not.toHaveProperty("expectedVersion");
    expect(notification.error).not.toHaveProperty("upgradeRequired");
  });

  it("uses the generic runtime fallback for an incomplete ErrorResponse-shaped reason", () => {
    const notification = createRuntimeErrorNotification(
      { kind: "unhandledrejection", reason: { ...VALID_ERROR_RESPONSE, error_id: undefined }, now: 30_000 },
      t,
    );

    expect(notification.source).toBe("system");
    expect(notification.message).toBe(t("notifications.runtime.message"));
    expect(notification.details?.context).toMatchObject({ error_name: "object" });
  });

  it("builds a fallback notification with redacted bounded diagnostic context", () => {
    const notification = createRuntimeErrorNotification(
      {
        kind: "global-error",
        reason: new Error("token=abc ".repeat(40)),
        filename: "/src/App.tsx",
        lineno: 10,
        colno: 20,
        now: 30_000,
      },
      t,
    );

    expect(notification).toMatchObject({
      level: "error",
      source: "system",
      message: t("notifications.runtime.message"),
    });
    expect(notification.details?.context).toMatchObject({
      error_name: "Error",
      filename: "/src/App.tsx",
      lineno: 10,
      colno: 20,
    });
    expect(String(notification.details?.context?.message_summary)).toContain("... [truncated]");
  });

  it("keeps unknown object reasons bounded without serializing raw payloads", () => {
    const contextEntries = Object.fromEntries(Array.from({ length: 25 }, (_, index) => [`safe_${index}`, index]));
    const notification = createRuntimeErrorNotification(
      {
        kind: "unhandledrejection",
        reason: {
          message: "failed",
          token: "secret-token",
          nested: { authorization: "Bearer secret", safe: "ok" },
          ...contextEntries,
        },
        now: 30_000,
      },
      t,
    );

    const context = notification.details?.context ?? {};
    expect(Object.keys(context).length).toBeLessThanOrEqual(20);
    expect(context.message_summary).toBe("Object");
    expect(JSON.stringify(context)).not.toContain("secret-token");
  });

  it("uses the same dedupe key within a 30 second window and a new key after the window", () => {
    const error = new Error("same failure");

    const first = createRuntimeErrorNotification({ kind: "render", reason: error, now: 10_000 }, t);
    const second = createRuntimeErrorNotification({ kind: "render", reason: error, now: 29_999 }, t);
    const third = createRuntimeErrorNotification({ kind: "render", reason: error, now: 30_000 }, t);

    expect(first.dedupeKey).toBe(second.dedupeKey);
    expect(third.dedupeKey).not.toBe(first.dedupeKey);
  });

  it("uses the same dedupe key when the same error is observed through different runtime paths", () => {
    const error = new Error("same runtime failure");

    const renderNotification = createRuntimeErrorNotification(
      {
        kind: "render",
        reason: error,
        componentStack: "at RootPage",
        now: 10_000,
      },
      t,
    );
    const globalNotification = createRuntimeErrorNotification(
      {
        kind: "global-error",
        reason: error,
        filename: "/src/App.tsx",
        lineno: 12,
        colno: 4,
        now: 10_000,
      },
      t,
    );
    const rejectionNotification = createRuntimeErrorNotification(
      {
        kind: "unhandledrejection",
        reason: error,
        eventType: "unhandledrejection",
        now: 10_000,
      },
      t,
    );

    expect(renderNotification.dedupeKey).toBe(globalNotification.dedupeKey);
    expect(renderNotification.dedupeKey).toBe(rejectionNotification.dedupeKey);
    expect(globalNotification.details?.context).toMatchObject({
      filename: "/src/App.tsx",
      lineno: 12,
      colno: 4,
    });
  });

  it("does not leak raw runtime message through the toast-facing message", () => {
    vi.spyOn(Date, "now").mockReturnValue(30_000);
    const notification = createRuntimeErrorNotification(
      { kind: "global-error", reason: new Error("private implementation detail") },
      t,
    );

    expect(notification.message).toBe(t("notifications.runtime.message"));
    expect(notification.message).not.toContain("private implementation detail");
  });

  it("classifies ResizeObserver delivery loop messages as benign browser noise", () => {
    expect(isBenignResizeObserverLoopError("ResizeObserver loop completed with undelivered notifications.")).toBe(true);
    expect(isBenignResizeObserverLoopError(new Error("ResizeObserver loop limit exceeded"))).toBe(true);
    expect(isBenignResizeObserverLoopError(new Error("ResizeObserver failed for another reason"))).toBe(false);
  });
});
