import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { toast } from "sonner";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { buildErrorId } from "@/test/utils/semantic-type-builders";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ErrorResponse } from "@/types/api/types.gen";
import { CLIENT_ERROR_CODE, ClientCodedError, type OperationError } from "@/types/errors";
import type { NotificationSource } from "@/types/notifications";
import { NotificationProvider, useNotificationActions, useNotificationHistory } from "./NotificationProvider";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

const wrapper = ({ children }: { children: ReactNode }) => <NotificationProvider>{children}</NotificationProvider>;

const useCombined = () => ({
  actions: useNotificationActions(),
  history: useNotificationHistory(),
  apiErrorHandler: useApiErrorHandler("chat"),
});

describe("NotificationProvider reportOperationFailure", () => {
  const apiError: OperationError = {
    source: "api",
    code: CHAT_ERROR_CODE.SESSION_NOT_FOUND,
    message: "Session not found",
    detail: "detail text",
    context: { status_code: 404 },
    retryable: false,
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it.each<NotificationSource>(["api", "media", "settings", "workflow", "chat", "auth"])(
    "reports one toast and one history item for a %s operation owner",
    (source) => {
      const { result } = renderHook(useCombined, { wrapper });

      act(() => {
        result.current.actions.reportOperationFailure(
          { source: "client", message: `client-secret-${source}`, retryable: false },
          { source, operationMessage: `Safe ${source} operation message` },
        );
      });

      expect(toast.error).toHaveBeenCalledTimes(1);
      expect(result.current.history).toHaveLength(1);
      expect(result.current.history[0]).toMatchObject({
        kind: "operation-failure",
        source,
        message: `Safe ${source} operation message`,
      });
      expect(JSON.stringify(result.current.history[0])).not.toContain(`client-secret-${source}`);
    },
  );

  it("keeps common details and error metadata separate on the history item", () => {
    const { result } = renderHook(useCombined, { wrapper });

    act(() => {
      result.current.actions.reportOperationFailure(apiError, {
        source: "chat",
        operationMessage: "Failed to open the conversation.",
      });
    });

    expect(result.current.history[0]).toMatchObject({
      kind: "operation-failure",
      source: "chat",
      message: "Failed to open the conversation.",
      details: {
        detail: "detail text",
        context: { status_code: 404 },
      },
      error: {
        code: apiError.code,
        reason: "Session not found",
        retryable: false,
      },
    });
  });

  it("keeps automatic save backend details in one history item with a safe toast", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:00:00Z"));
    const { result } = renderHook(useCombined, { wrapper });
    const backendError = {
      error_code: CHAT_ERROR_CODE.GENERAL,
      error_id: buildErrorId(),
      category: "chat",
      detail: "backend save detail",
      context: { save_attempt: 1 },
      workflow_error_policy: null,
      timestamp: "2026-01-01T00:00:00Z",
    } satisfies ErrorResponse;

    act(() => {
      result.current.apiErrorHandler.handleError(backendError, "chat.save.failedRetryable", "chat-auto-save");
      result.current.apiErrorHandler.handleError(backendError, "chat.save.failedRetryable", "chat-auto-save");
    });

    expect(toast.error).toHaveBeenCalledTimes(2);
    expect(toast.error).toHaveBeenCalledWith("chat.save.failedRetryable", expect.anything());
    expect(vi.mocked(toast.error).mock.calls[0]?.[1]?.id).toBe(vi.mocked(toast.error).mock.calls[1]?.[1]?.id);
    expect(result.current.history).toHaveLength(1);
    expect(result.current.history[0]).toMatchObject({
      source: "chat",
      message: "chat.save.failedRetryable",
      details: {
        detail: "backend save detail",
        context: { save_attempt: 1 },
      },
      error: {
        code: CHAT_ERROR_CODE.GENERAL,
      },
    });
  });

  it("keeps backend-sourced context values without additional redaction", () => {
    const { result } = renderHook(useCombined, { wrapper });

    act(() => {
      result.current.actions.reportOperationFailure(
        { ...apiError, context: { status_code: 400, error_type: "invalid_request_error" } },
        { source: "api", operationMessage: "Request failed." },
      );
    });

    expect(result.current.history[0]?.details?.context).toEqual({
      status_code: 400,
      error_type: "invalid_request_error",
    });
  });

  it("does not retain frontend-generated message, detail, context, or cause", () => {
    const { result } = renderHook(useCombined, { wrapper });

    act(() => {
      result.current.actions.reportOperationFailure(
        {
          source: "client",
          message: "client-secret-message",
          detail: "client-secret-detail",
          context: { token: "abc123", authorization: "Bearer xyz", safe: "client-secret-context" },
          retryable: false,
          cause: new Error("client-secret-cause"),
        },
        { source: "settings", operationMessage: "Failed to save settings." },
      );
    });

    expect(result.current.history[0]).toMatchObject({
      kind: "operation-failure",
      source: "settings",
      message: "Failed to save settings.",
      error: { retryable: false },
    });
    expect(JSON.stringify(result.current.history[0])).not.toContain("client-secret");
    expect(result.current.history[0]?.details?.context).toBeUndefined();
  });

  it("shows the recognized client code's translated reason but never a token/authorization/secret bearing raw cause", () => {
    const { result } = renderHook(useCombined, { wrapper });
    const cause = new Error("token=abc123 authorization=Bearer xyz secret=shh");

    act(() => {
      result.current.actions.reportOperationFailure(
        {
          source: "client",
          code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
          message: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
          retryable: false,
          cause: new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT, cause),
        },
        { source: "chat", operationMessage: "Couldn't generate a title." },
      );
    });

    expect(result.current.history[0]).toMatchObject({
      kind: "operation-failure",
      source: "chat",
      message: "Couldn't generate a title.",
      error: {
        code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
        reason: "The title generator did not return a title. Please try again.",
        retryable: false,
      },
    });
    expect(JSON.stringify(result.current.history[0])).not.toContain("abc123");
    expect(JSON.stringify(result.current.history[0])).not.toContain("Bearer xyz");
    expect(JSON.stringify(result.current.history[0])).not.toContain("shh");
  });

  it("keeps the same explicit scope separate for different operation sources", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:00:00Z"));
    const { result } = renderHook(useCombined, { wrapper });
    const error: OperationError = { source: "client", message: "Failed to fetch", retryable: false };

    act(() => {
      result.current.actions.reportOperationFailure(error, {
        source: "settings",
        operationMessage: "Failed to save settings.",
        dedupeScope: "save",
      });
      result.current.actions.reportOperationFailure(error, {
        source: "media",
        operationMessage: "Failed to save media.",
        dedupeScope: "save",
      });
    });

    expect(result.current.history).toHaveLength(2);
    expect(new Set(vi.mocked(toast.error).mock.calls.map((call) => call[1]?.id))).toHaveProperty("size", 2);
  });

  it("limits explicit operation dedupe scopes to one time bucket", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:00:00Z"));
    const { result } = renderHook(useCombined, { wrapper });
    const error: OperationError = { source: "client", message: "Failed to fetch", retryable: false };

    act(() => {
      result.current.actions.reportOperationFailure(error, {
        source: "settings",
        operationMessage: "Failed to save settings.",
        dedupeScope: "settings-save",
      });
    });
    vi.setSystemTime(new Date("2026-01-01T00:00:30Z"));
    act(() => {
      result.current.actions.reportOperationFailure(error, {
        source: "settings",
        operationMessage: "Failed to save settings.",
        dedupeScope: "settings-save",
      });
    });

    expect(result.current.history).toHaveLength(2);
    expect(new Set(vi.mocked(toast.error).mock.calls.map((call) => call[1]?.id))).toHaveProperty("size", 2);
  });

  it("dedupes only the same scoped operation and error within one time bucket", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:00:00Z"));
    const { result } = renderHook(useCombined, { wrapper });

    act(() => {
      result.current.actions.reportOperationFailure(
        { source: "client", message: "Failed to fetch", retryable: false },
        {
          source: "settings",
          operationMessage: "Failed to save settings.",
          dedupeScope: "settings-save",
        },
      );
      result.current.actions.reportOperationFailure(
        { source: "client", message: "Failed to fetch", retryable: false },
        {
          source: "settings",
          operationMessage: "Failed to save settings.",
          dedupeScope: "settings-save",
        },
      );
      result.current.actions.reportOperationFailure(
        { source: "client", message: "Request timed out", retryable: false },
        {
          source: "settings",
          operationMessage: "Failed to save settings.",
          dedupeScope: "settings-save",
        },
      );
    });

    expect(result.current.history).toHaveLength(2);
    expect(new Set(vi.mocked(toast.error).mock.calls.map((call) => call[1]?.id))).toHaveProperty("size", 2);
  });
});
