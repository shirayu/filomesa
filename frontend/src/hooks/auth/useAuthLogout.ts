import type { QueryClient } from "@tanstack/react-query";
import type { TFunction } from "i18next";
import { useCallback } from "react";
import type { NavigateFunction } from "react-router";
import { ROUTES } from "@/constants/routes.gen";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useLogoutRemainingSessionNotifier } from "@/hooks/auth/authLogoutNotification";
import type { AuthRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import type { useOptionalNotificationActions } from "@/hooks/useNotifications";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";

interface UseAuthLogoutOptions {
  authRecoveryService: AuthRecoveryService;
  queryClient: QueryClient;
  navigate: NavigateFunction;
  clearLocalAuthSession: () => void;
  notificationActions: ReturnType<typeof useOptionalNotificationActions>;
  t: TFunction;
}

/**
 * Owns the normal logout, all-devices logout, and password-change local-only
 * logout completion actions for AuthProvider. Sequencing contract (Task 01-02):
 * local-first cleanup, cross-tab `auth.logout` event, server mutation, success
 * notification with the generated remaining-session count (skipped on server
 * failure), then login navigation. `completeLocalLogout` never calls a server
 * logout endpoint; it exists for flows where the backend already revoked every
 * session as a side effect (e.g. password change), so a second server logout
 * call would be redundant.
 */
export const useAuthLogout = ({
  authRecoveryService,
  queryClient,
  navigate,
  clearLocalAuthSession,
  notificationActions,
  t,
}: UseAuthLogoutOptions) => {
  const logoutMutation = useApiMutation({
    mutationFn: () => authService.logout(),
    failurePolicy: {
      kind: "report",
      source: "auth",
      operationMessage: t("auth.logoutFailed"),
      dedupeScope: "auth-logout",
    },
    authRecoveryPolicy: { mode: "disabled" },
  });
  const logoutAllMutation = useApiMutation({
    mutationFn: () => authService.logoutAll(),
    failurePolicy: {
      kind: "report",
      source: "auth",
      operationMessage: t("auth.logoutAllFailed"),
      dedupeScope: "auth-logout-all",
    },
    authRecoveryPolicy: { mode: "disabled" },
  });

  const notifyRemainingSessionCount = useLogoutRemainingSessionNotifier(notificationActions, t);

  const runLocalFirstLogout = useCallback(async () => {
    authRecoveryService.advanceGeneration();
    await queryClient.cancelQueries();
    clearLocalAuthSession();
    authRecoveryService.setRecoveryEnabled(false);
    crossTabEventService.publish({ type: CROSS_TAB_EVENT_TYPE.AUTH_LOGOUT, payload: {} });
  }, [authRecoveryService, clearLocalAuthSession, queryClient]);

  const logout = async () => {
    await runLocalFirstLogout();
    try {
      const response = await logoutMutation.mutateAsync();
      notifyRemainingSessionCount(response, { isAllDevices: false });
    } catch {
      // Server failure: local cleanup already happened; skip the count notification.
    } finally {
      void navigate(ROUTES.LOGIN);
    }
  };

  const logoutAllDevices = async () => {
    await runLocalFirstLogout();
    try {
      const response = await logoutAllMutation.mutateAsync();
      notifyRemainingSessionCount(response, { isAllDevices: true });
    } catch {
      // Server failure: local cleanup already happened; skip the count notification.
    } finally {
      void navigate(ROUTES.LOGIN);
    }
  };

  const completeLocalLogout = () => {
    authRecoveryService.advanceGeneration();
    clearLocalAuthSession();
    authRecoveryService.setRecoveryEnabled(false);
    crossTabEventService.publish({ type: CROSS_TAB_EVENT_TYPE.AUTH_LOGOUT, payload: {} });
    void navigate(ROUTES.LOGIN);
  };

  return {
    logout,
    logoutAllDevices,
    completeLocalLogout,
    isLoggingOut: logoutMutation.isPending,
    isLoggingOutAllDevices: logoutAllMutation.isPending,
  };
};
