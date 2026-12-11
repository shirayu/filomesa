import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { toast } from "sonner";
import { describe, expect, it, vi } from "vitest";
import { useNotificationHistory } from "@/features/notifications/NotificationProvider";
import { NotificationSystemProvider } from "@/features/notifications/NotificationSystemProvider";
import { isErrorAlreadyReported } from "@/features/notifications/reportedErrorRegistry";
import i18n from "@/lib/i18n";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import { CLIENT_ERROR_CODE, ClientCodedError, ClientDetailedError } from "@/types/errors";
import { useApiErrorHandler } from "./useApiErrorHandler";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

const wrapper = ({ children }: { children: ReactNode }) => (
  <I18nextProvider i18n={i18n}>
    <NotificationSystemProvider>{children}</NotificationSystemProvider>
  </I18nextProvider>
);

const useCombined = () => ({ handler: useApiErrorHandler("api"), history: useNotificationHistory() });

const useMultipleOwners = () => ({
  media: useApiErrorHandler("media"),
  settings: useApiErrorHandler("settings"),
  history: useNotificationHistory(),
});

describe("useApiErrorHandler notification integration", () => {
  it("routes handleSuccess through the notification provider instead of calling sonner directly", () => {
    const { result } = renderHook(useCombined, { wrapper });

    act(() => {
      result.current.handler.handleSuccess("Saved");
    });

    expect(toast.success).toHaveBeenCalledWith("Saved", expect.anything());
  });

  it("records handleError's normalized detail/context/code in notification history", () => {
    const { result } = renderHook(useCombined, { wrapper });

    act(() => {
      result.current.handler.handleError({ message: "boom", context: { status_code: 500 } }, "default message");
    });

    expect(toast.error).toHaveBeenCalledTimes(1);
    expect(result.current.history[0]).toMatchObject({
      kind: "operation-failure",
      source: "api",
      message: "default message",
      error: { retryable: false },
    });
    expect(JSON.stringify(result.current.history[0])).not.toContain("boom");
    expect(result.current.history[0]?.details?.context).toBeUndefined();
  });

  it("notifyError records the already-normalized OperationError without re-normalizing", () => {
    const { result } = renderHook(useCombined, { wrapper });

    act(() => {
      result.current.handler.notifyError(
        {
          source: "api",
          code: undefined,
          message: "already normalized",
          detail: "detail text",
          retryable: false,
        },
        { source: "api", operationMessage: "Request failed." },
      );
    });

    expect(toast.error).toHaveBeenCalledWith("Request failed.", expect.anything());
    expect(result.current.history[0]).toMatchObject({
      kind: "operation-failure",
      message: "Request failed.",
      error: { retryable: false },
    });
  });

  it("does not dedupe different operation sources that receive the same raw error", () => {
    const { result } = renderHook(useMultipleOwners, { wrapper });
    const error = new TypeError("Failed to fetch");

    act(() => {
      result.current.settings.handleError(error, "Failed to save settings.");
      result.current.media.handleError(error, "Failed to delete media.");
    });

    expect(toast.error).toHaveBeenCalledTimes(2);
    expect(vi.mocked(toast.error).mock.calls.map((call) => call[1]?.id)).toEqual([undefined, undefined]);
    expect(result.current.history).toHaveLength(2);
    expect(result.current.history).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ source: "settings", message: "Failed to save settings." }),
        expect.objectContaining({ source: "media", message: "Failed to delete media." }),
      ]),
    );
  });

  it("shows the code translation as history reason while the toast body stays the caller's operation message", () => {
    const { result } = renderHook(useCombined, { wrapper });
    const err = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT, new Error("raw-internal-cause"));

    act(() => {
      result.current.handler.handleError(err, "Couldn't generate a title.");
    });

    expect(toast.error).toHaveBeenCalledWith("Couldn't generate a title.", expect.anything());
    expect(result.current.history[0]).toMatchObject({
      kind: "operation-failure",
      message: "Couldn't generate a title.",
      error: {
        code: CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT,
        reason: i18n.t(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT),
        retryable: false,
      },
    });
    expect(JSON.stringify(result.current.history[0])).not.toContain("raw-internal-cause");
  });

  it("surfaces ClientDetailedError's dynamic safeDetail in the toast history detail", () => {
    const { result } = renderHook(useCombined, { wrapper });
    const err = new ClientDetailedError(
      CHAT_ERROR_CODE.IMPORT_PARSE_ERROR,
      "Failed to parse JSON file: SyntaxError: Unexpected token } in JSON at position 42",
    );

    act(() => {
      result.current.handler.handleError(err, "Failed to import chat");
    });

    expect(toast.error).toHaveBeenCalledWith("Failed to import chat", expect.anything());
    expect(result.current.history[0]).toMatchObject({
      kind: "operation-failure",
      message: "Failed to import chat",
      details: {
        detail: "Failed to parse JSON file: SyntaxError: Unexpected token } in JSON at position 42",
      },
      error: {
        code: CHAT_ERROR_CODE.IMPORT_PARSE_ERROR,
        retryable: false,
      },
    });
  });

  it("marks a thrown Error object as reported so a later unhandledrejection for it is suppressed", () => {
    const { result } = renderHook(useCombined, { wrapper });
    const error = new Error("chat import failed: SyntaxError in JSON at position 4");

    expect(isErrorAlreadyReported(error)).toBe(false);

    act(() => {
      result.current.handler.handleError(error, "Failed to import chat");
    });

    expect(isErrorAlreadyReported(error)).toBe(true);
  });

  it("does not dedupe distinct operations from the same source without an explicit scope", () => {
    const { result } = renderHook(
      () => ({ handler: useApiErrorHandler("settings"), history: useNotificationHistory() }),
      {
        wrapper,
      },
    );
    const error = new TypeError("Failed to fetch");

    act(() => {
      result.current.handler.handleError(error, "Failed to save settings.");
      result.current.handler.handleError(error, "Failed to save the model library.");
    });

    expect(result.current.history).toHaveLength(2);
    expect(result.current.history.map((item) => item.message)).toEqual([
      "Failed to save the model library.",
      "Failed to save settings.",
    ]);
  });
});
