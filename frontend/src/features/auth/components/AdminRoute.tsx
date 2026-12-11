import { useTranslation } from "react-i18next";
import { Navigate, useLocation } from "react-router";
import { VIEWPORT_LAYOUT } from "@/components/layout/layout-tokens";
import { ROUTES } from "@/constants/routes.gen";
import { useAuth } from "@/hooks/auth/useAuth";
import { NotificationSettingsSync } from "@/hooks/useNotificationSettingsSync";
import { UserSettingProvider } from "@/hooks/useUserSetting";
import { AUTH_STATUS } from "@/types/api/contracts.gen";
import { AuthExpiredOverlay } from "./AuthExpiredOverlay";

interface AdminRouteProps {
  children: React.ReactNode;
}

export const AdminRoute = ({ children }: AdminRouteProps) => {
  const { authStatus, isLoggingIn, login, loginError, user, isLoading, isAuthenticated } = useAuth();
  const { t } = useTranslation();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className={`${VIEWPORT_LAYOUT.minimum} flex items-center justify-center`}>{t("common.states.loading")}</div>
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

  if (user?.role !== "admin") {
    return <Navigate to={ROUTES.ROOT} replace />;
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
