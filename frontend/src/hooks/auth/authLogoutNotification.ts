import type { TFunction } from "i18next";
import { useCallback } from "react";
import type { useOptionalNotificationActions } from "@/hooks/useNotifications";
import type { LogoutResponse } from "@/types/api/types.gen";

type OptionalNotificationActions = ReturnType<typeof useOptionalNotificationActions>;

/**
 * Builds the logout-success notifier used by AuthProvider's logout owner. Reports the
 * generated `remaining_active_session_count` to the shared notification owner so the
 * user learns whether other sessions are still active after a normal logout, or that
 * every session ended after an all-devices logout. Server failures must not call this;
 * AuthProvider skips the notification when the logout/logout-all mutation rejects.
 *
 * `remaining_active_session_count === 0` is ambiguous on its own: a normal logout with
 * no other active sessions also reports `0`, but is not an all-devices logout. Callers
 * must pass `isAllDevices` so a normal logout never gets the all-devices message.
 */
export const useLogoutRemainingSessionNotifier = (notificationActions: OptionalNotificationActions, t: TFunction) =>
  useCallback(
    (response: LogoutResponse, { isAllDevices }: { isAllDevices: boolean }) => {
      if (!notificationActions) {
        return;
      }
      const remaining = response.remaining_active_session_count;
      const message = isAllDevices
        ? t("auth.logoutSuccess.allDevices")
        : remaining === 0
          ? t("auth.logoutSuccess.noOtherSessions")
          : remaining === 1
            ? t("auth.logoutSuccess.withOtherSessionsOne", { count: remaining })
            : t("auth.logoutSuccess.withOtherSessionsOther", { count: remaining });
      notificationActions.notify({ kind: "user-message", level: "success", source: "auth", message });
    },
    [notificationActions, t],
  );
