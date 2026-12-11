import { useTranslation } from "react-i18next";
import { Navigate, useLocation } from "react-router";
import { VIEWPORT_LAYOUT } from "@/components/layout/layout-tokens";
import { ROUTES } from "@/constants/routes.gen";
import { SEMANTIC_COLORS } from "@/constants/ui";
import { useAuth } from "@/hooks/auth/useAuth";
import { NotificationSettingsSync } from "@/hooks/useNotificationSettingsSync";
import { UserSettingProvider } from "@/hooks/useUserSetting";
import { AUTH_STATUS } from "@/types/api/contracts.gen";
import { AuthExpiredOverlay } from "./AuthExpiredOverlay";

interface ProtectedRouteProps {
  children: React.ReactNode;
  requireAdmin?: boolean;
}

export const ProtectedRoute = ({ children, requireAdmin = false }: ProtectedRouteProps) => {
  const { authStatus, isAuthenticated, isLoggingIn, login, loginError, user, isLoading: authLoading } = useAuth();
  const { t } = useTranslation();
  const location = useLocation();

  if (authLoading) {
    return (
      <div className={`${VIEWPORT_LAYOUT.minimum} flex items-center justify-center`}>
        <div className="text-lg">{t("common.states.loading")}</div>
      </div>
    );
  }

  if (authStatus === AUTH_STATUS.UNAUTHENTICATED || !isAuthenticated) {
    return (
      <Navigate
        to={ROUTES.LOGIN}
        state={{ from: { pathname: location.pathname, search: location.search, hash: location.hash } }}
        replace
      />
    );
  }

  if (requireAdmin && user?.role !== "admin") {
    return (
      <div className={`${VIEWPORT_LAYOUT.minimum} flex items-center justify-center`}>
        <div className={`${SEMANTIC_COLORS.DANGER} text-lg`}>{t("error.auth.loginResponseInvalid")}</div>
      </div>
    );
  }

  return (
    <UserSettingProvider>
      <NotificationSettingsSync />
      {children}
      {authStatus === AUTH_STATUS.EXPIRED && (
        <AuthExpiredOverlay isLoggingIn={isLoggingIn} login={login} loginError={loginError} />
      )}
    </UserSettingProvider>
  );
};
