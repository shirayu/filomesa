import { renderHook } from "@testing-library/react";
import type { TFunction } from "i18next";
import i18next from "i18next";
import { describe, expect, it, vi } from "vitest";
import { useLogoutRemainingSessionNotifier } from "@/hooks/auth/authLogoutNotification";
import authTranslations from "@/locales/en/auth.json";
import type { LogoutResponse } from "@/types/api/types.gen";
import type { NotificationInput } from "@/types/notifications";

const makeT = (): TFunction => {
  const instance = i18next.createInstance();
  void instance.init({ lng: "en", resources: { en: { translation: { auth: authTranslations } } } });
  return instance.t;
};

const makeNotificationActions = (notify: (event: NotificationInput) => string) => ({
  notify,
  reportOperationFailure: vi.fn(),
  dismiss: vi.fn(),
  markRead: vi.fn(),
  clearAll: vi.fn(),
  clearRead: vi.fn(),
  clearBySource: vi.fn(),
  activateScope: vi.fn(),
  deactivateScope: vi.fn(),
  promoteScope: vi.fn(),
});

const buildResponse = (remaining: number): LogoutResponse => ({
  message: "Logged out",
  remaining_active_session_count: remaining,
});

describe("useLogoutRemainingSessionNotifier", () => {
  it("shows the all-devices message only when the caller reports an all-devices logout", () => {
    const notify = vi.fn((): string => "notification-id");
    const { result } = renderHook(() => useLogoutRemainingSessionNotifier(makeNotificationActions(notify), makeT()));

    result.current(buildResponse(0), { isAllDevices: true });

    expect(notify).toHaveBeenCalledWith(
      expect.objectContaining({ message: authTranslations.logoutSuccess.allDevices }),
    );
  });

  it("does not show the all-devices message for a normal logout with no other active sessions", () => {
    const notify = vi.fn((): string => "notification-id");
    const { result } = renderHook(() => useLogoutRemainingSessionNotifier(makeNotificationActions(notify), makeT()));

    result.current(buildResponse(0), { isAllDevices: false });

    expect(notify).toHaveBeenCalledWith(
      expect.objectContaining({ message: authTranslations.logoutSuccess.noOtherSessions }),
    );
  });

  it("reports the remaining session count for a normal logout with other active sessions", () => {
    const notify = vi.fn((): string => "notification-id");
    const { result } = renderHook(() => useLogoutRemainingSessionNotifier(makeNotificationActions(notify), makeT()));

    result.current(buildResponse(2), { isAllDevices: false });

    expect(notify).toHaveBeenCalledWith(
      expect.objectContaining({
        message: authTranslations.logoutSuccess.withOtherSessionsOther.replace("{{count, number}}", "2"),
      }),
    );
  });

  it("does nothing when the notification owner is unavailable", () => {
    const { result } = renderHook(() => useLogoutRemainingSessionNotifier(null, makeT()));

    expect(() => result.current(buildResponse(0), { isAllDevices: true })).not.toThrow();
  });
});
