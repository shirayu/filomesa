import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { NotificationSettings } from "@/types/api/types.gen";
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

const useCombined = () => ({ actions: useNotificationActions(), history: useNotificationHistory() });

describe("NotificationProvider", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows a toast and records history exactly once per notify call", () => {
    const { result } = renderHook(useCombined, { wrapper });

    act(() => {
      result.current.actions.notify({ kind: "user-message", level: "error", source: "api", message: "failed" });
    });

    expect(toast.error).toHaveBeenCalledTimes(1);
    expect(toast.error).toHaveBeenCalledWith("failed", expect.anything());
  });

  it("dispatches to the level-specific Sonner call for each level", () => {
    const { result } = renderHook(useCombined, { wrapper });

    act(() => {
      result.current.actions.notify({ kind: "user-message", level: "success", source: "system", message: "ok" });
      result.current.actions.notify({ kind: "user-message", level: "warning", source: "system", message: "careful" });
      result.current.actions.notify({ kind: "user-message", level: "info", source: "system", message: "fyi" });
    });

    expect(toast.success).toHaveBeenCalledWith("ok", expect.anything());
    expect(toast.warning).toHaveBeenCalledWith("careful", expect.anything());
    expect(toast.info).toHaveBeenCalledWith("fyi", expect.anything());
  });

  it("does not throw when a notification arrives asynchronously after unmount", async () => {
    const { result, unmount } = renderHook(useCombined, { wrapper });
    const notify = result.current.actions.notify;

    unmount();

    expect(() => {
      notify({ kind: "user-message", level: "error", source: "api", message: "late" });
    }).not.toThrow();
  });

  describe("history commands", () => {
    it("wires dismiss through to the history store", () => {
      const { result } = renderHook(useCombined, { wrapper });

      act(() => {
        result.current.actions.notify({ kind: "user-message", level: "warning", source: "system", message: "one" });
      });
      const firstId = result.current.history[0]?.id satisfies string;
      act(() => {
        result.current.actions.notify({ kind: "user-message", level: "warning", source: "system", message: "two" });
      });

      act(() => {
        result.current.actions.dismiss(firstId);
      });

      expect(result.current.history.map((item) => item.message)).toEqual(["two"]);
    });
  });

  describe("settings", () => {
    const wrapperWithSettings = (settings: NotificationSettings) => {
      // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
      const Wrapper = ({ children }: { children: ReactNode }) => (
        <NotificationProvider settings={settings}>{children}</NotificationProvider>
      );
      return Wrapper;
    };

    it("does not record success or info history by default", () => {
      const { result } = renderHook(useCombined, { wrapper });

      act(() => {
        result.current.actions.notify({ kind: "user-message", level: "success", source: "system", message: "saved" });
        result.current.actions.notify({ kind: "user-message", level: "info", source: "system", message: "fyi" });
      });

      expect(toast.success).toHaveBeenCalledWith("saved", expect.anything());
      expect(toast.info).toHaveBeenCalledWith("fyi", expect.anything());
      expect(result.current.history).toEqual([]);
    });

    it("records warning and error history by default", () => {
      const { result } = renderHook(useCombined, { wrapper });

      act(() => {
        result.current.actions.notify({ kind: "user-message", level: "warning", source: "system", message: "careful" });
        result.current.actions.notify({ kind: "user-message", level: "error", source: "system", message: "failed" });
      });

      expect(result.current.history.map((item) => item.message)).toEqual(["failed", "careful"]);
    });

    it("records success and info history when the history settings are enabled", () => {
      const { result } = renderHook(useCombined, {
        wrapper: wrapperWithSettings({
          ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
          record_success_history: true,
          record_info_history: true,
        }),
      });

      act(() => {
        result.current.actions.notify({ kind: "user-message", level: "success", source: "system", message: "saved" });
        result.current.actions.notify({ kind: "user-message", level: "info", source: "system", message: "fyi" });
      });

      expect(result.current.history.map((item) => item.message)).toEqual(["fyi", "saved"]);
    });

    it("suppresses success toasts without suppressing enabled success history", () => {
      const { result } = renderHook(useCombined, {
        wrapper: wrapperWithSettings({
          ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
          show_success_toasts: false,
          record_success_history: true,
        }),
      });

      act(() => {
        result.current.actions.notify({ kind: "user-message", level: "success", source: "system", message: "saved" });
      });

      expect(toast.success).not.toHaveBeenCalled();
      expect(result.current.history.map((item) => item.message)).toEqual(["saved"]);
    });

    it("suppresses info toasts without suppressing enabled info history", () => {
      const { result } = renderHook(useCombined, {
        wrapper: wrapperWithSettings({
          ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
          show_info_toasts: false,
          record_info_history: true,
        }),
      });

      act(() => {
        result.current.actions.notify({ kind: "user-message", level: "info", source: "system", message: "fyi" });
      });

      expect(toast.info).not.toHaveBeenCalled();
      expect(result.current.history.map((item) => item.message)).toEqual(["fyi"]);
    });

    it("does not record discarded history even when the level history setting is enabled", () => {
      const { result } = renderHook(useCombined, {
        wrapper: wrapperWithSettings({
          ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
          record_success_history: true,
        }),
      });

      act(() => {
        result.current.actions.notify({
          kind: "user-message",
          level: "success",
          source: "system",
          message: "discarded",
          historyPolicy: "discard",
        });
      });

      expect(toast.success).toHaveBeenCalledWith("discarded", expect.anything());
      expect(result.current.history).toEqual([]);
    });

    it("suppresses only workflow user messages when workflow_notifications_enabled is false", () => {
      const { result } = renderHook(useCombined, {
        wrapper: wrapperWithSettings({
          ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
          workflow_notifications_enabled: false,
        }),
      });

      act(() => {
        result.current.actions.notify({
          kind: "user-message",
          level: "error",
          source: "workflow",
          message: "step message",
        });
      });

      expect(toast.error).not.toHaveBeenCalled();
      expect(result.current.history).toEqual([]);
    });

    it("does not suppress workflow operation or runtime failures", () => {
      const { result } = renderHook(useCombined, {
        wrapper: wrapperWithSettings({
          ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
          workflow_notifications_enabled: false,
        }),
      });

      act(() => {
        result.current.actions.reportOperationFailure(
          { source: "workflow", message: "client-secret-workflow", retryable: false },
          { source: "workflow", operationMessage: "A workflow operation failed." },
        );
        result.current.actions.notify({
          kind: "runtime-failure",
          level: "error",
          source: "workflow",
          message: "The workflow runtime failed.",
          error: { retryable: false },
        });
      });

      expect(toast.error).toHaveBeenCalledTimes(2);
      expect(result.current.history.map((item) => item.message)).toEqual([
        "The workflow runtime failed.",
        "A workflow operation failed.",
      ]);
    });

    it("still shows error toasts even when workflow_notifications_enabled is false for non-workflow sources", () => {
      const { result } = renderHook(useCombined, {
        wrapper: wrapperWithSettings({
          ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
          workflow_notifications_enabled: false,
        }),
      });

      act(() => {
        result.current.actions.notify({ kind: "user-message", level: "error", source: "api", message: "failed" });
      });

      expect(toast.error).toHaveBeenCalledTimes(1);
      expect(result.current.history).toHaveLength(1);
    });

    it("drops common detail context from history when save_error_context is false, keeping code/detail", () => {
      const { result } = renderHook(useCombined, {
        wrapper: wrapperWithSettings({
          ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
          save_error_context: false,
        }),
      });

      act(() => {
        result.current.actions.notify({
          kind: "user-message",
          level: "error",
          source: "api",
          message: "failed",
          details: { detail: "detail text", context: { status_code: 404 } },
          error: { code: "error.chat.sessionNotFound" },
        });
      });

      expect(result.current.history[0]).toMatchObject({
        details: { detail: "detail text", context: undefined },
        error: { code: "error.chat.sessionNotFound" },
      });
    });

    it("caps history length at the configured history_max_items", () => {
      const { result } = renderHook(useCombined, {
        wrapper: wrapperWithSettings({
          ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
          history_max_items: 2,
        }),
      });

      act(() => {
        result.current.actions.notify({ kind: "user-message", level: "warning", source: "system", message: "one" });
        result.current.actions.notify({ kind: "user-message", level: "warning", source: "system", message: "two" });
        result.current.actions.notify({ kind: "user-message", level: "warning", source: "system", message: "three" });
      });

      expect(result.current.history.map((item) => item.message)).toEqual(["three", "two"]);
    });
  });
});
