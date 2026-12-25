import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { resolveAuthBootstrapResult, shouldRevalidateAuthOnRouteEntry } from "@/hooks/auth/authBootstrap";
import { useAuthRecoveryService } from "@/hooks/auth/authRecoveryContext";
import { type LoginOptions, resolveLoginRedirectTarget } from "@/hooks/auth/authRedirect";
import { authService } from "@/hooks/auth/authService";
import { type LoginError, normalizeLoginError } from "@/hooks/auth/loginError";
import { useAuthLogout } from "@/hooks/auth/useAuthLogout";
import { useTokenRefresh } from "@/hooks/auth/useTokenRefresh";
import { useOptionalNotificationActions } from "@/hooks/useNotifications";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import { clearUserScopedStorage } from "@/services/storage";
import { AUTH_ERROR_CODE, AUTH_STATUS, type AuthStatus } from "@/types/api/contracts.gen";
import type { BodyLoginAuthLoginPost, LoginResponse, UserResponse } from "@/types/api/types.gen";

export type { AuthStatus } from "@/types/api/contracts.gen";

export interface AuthContextValue {
  user: UserResponse | null;
  authStatus: AuthStatus;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (credentials: BodyLoginAuthLoginPost, options?: LoginOptions) => void;
  /** Normal logout: revokes only the current browser session. */
  logout: () => Promise<void>;
  /** Danger action: revokes every active session for the user, including the current one. */
  logoutAllDevices: () => Promise<void>;
  /**
   * Local-only logout completion for flows where the backend already revoked every
   * session as a side effect (e.g. password change). Does not call a logout endpoint.
   */
  completeLocalLogout: () => void;
  loginError: LoginError | null;
  isLoggingIn: boolean;
  isLoggingOut: boolean;
  isLoggingOutAllDevices: boolean;
}
const AuthContext = createContext<AuthContextValue | null>(null);
interface AuthProviderProps {
  children: ReactNode;
}
export const AuthProvider = ({ children }: AuthProviderProps) => {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const authRecoveryService = useAuthRecoveryService();
  const { t } = useTranslation();
  const notificationActions = useOptionalNotificationActions();
  const [loginError, setLoginError] = useState<LoginError | null>(null);
  const authRequiredSnapshot = useSyncExternalStore(
    authRecoveryService.subscribeAuthRequiredMarker,
    authRecoveryService.getAuthRequiredSnapshot,
  );
  const isAuthExpired = authRequiredSnapshot !== null;
  const loginOptionsRef = useRef<LoginOptions>({ redirect: true });
  const { data: queriedUser, isLoading } = useApiQuery<UserResponse | null>({
    failurePolicy: { kind: "silent" },
    queryKey: CACHE_KEYS.AUTH_USER,
    queryFn: (signal) => authService.getCurrentUser({ signal }),
    staleTime: CACHE_CONFIG.AUTH.staleTime,
    gcTime: CACHE_CONFIG.AUTH.gcTime,
    enabled: !isAuthExpired && authRecoveryService.canRecover(),
    authRecoveryPolicy:
      location.pathname === ROUTES.LOGIN
        ? { mode: "disabled" }
        : {
            mode: "bootstrap-once",
            resolve: (recovery, originalError) => resolveAuthBootstrapResult(queryClient, recovery, originalError),
          },
  });
  const cachedExpiredUser = isAuthExpired ? queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER) : null;
  const user = queriedUser ?? cachedExpiredUser ?? null;
  const authStatus: AuthStatus = user
    ? isAuthExpired
      ? AUTH_STATUS.EXPIRED
      : AUTH_STATUS.AUTHENTICATED
    : AUTH_STATUS.UNAUTHENTICATED;
  const { clearAllRefreshTimeouts, resetRefreshRetryCount, scheduleTokenRefresh } = useTokenRefresh({
    authStatus,
    locationPathname: location.pathname,
    queryClient,
  });
  const clearLocalAuthSession = useCallback(() => {
    clearAllRefreshTimeouts();
    resetRefreshRetryCount();
    authRecoveryService.clearAuthRequired();
    authService.clearAuth();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, null);
    queryClient.clear();
    clearUserScopedStorage();
  }, [authRecoveryService, clearAllRefreshTimeouts, queryClient, resetRefreshRetryCount]);
  const loginRouteActionRef = useRef<"redirected" | "cleared" | null>(null);
  const refetchCurrentUserFromBackend = useCallback(
    async (redirectIfOnLoginRoute = false) => {
      const result = await authRecoveryService.verifyCurrentUser(queryClient);
      if (result.status === "recovered") {
        authRecoveryService.clearAuthRequired();
        authRecoveryService.setRecoveryEnabled(true);
        resetRefreshRetryCount();
        scheduleTokenRefresh();
        if (redirectIfOnLoginRoute && location.pathname === ROUTES.LOGIN) {
          loginRouteActionRef.current = "redirected";
          void navigate(ROUTES.ROOT, { replace: true });
        }
        return;
      }
      if (result.status !== "stale") {
        void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.AUTH_USER });
      }
    },
    [authRecoveryService, location.pathname, navigate, queryClient, resetRefreshRetryCount, scheduleTokenRefresh],
  );
  useEffect(() => {
    authRecoveryService.setRecoveryEnabled(
      authStatus === AUTH_STATUS.AUTHENTICATED && location.pathname !== ROUTES.LOGIN,
    );
  }, [authRecoveryService, authStatus, location.pathname]);
  useEffect(() => {
    // lint: singleton-effect-exempt - AuthProvider owns auth recovery subscription lifecycle in this module
    const unsubscribeAuthRecovered = authRecoveryService.subscribeAuthRecovered(() => {
      resetRefreshRetryCount();
      scheduleTokenRefresh();
      crossTabEventService.publish({ type: CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED, payload: {} });
    });

    return () => {
      unsubscribeAuthRecovered();
    };
  }, [authRecoveryService, resetRefreshRetryCount, scheduleTokenRefresh]);
  useEffect(() => {
    // lint: singleton-effect-exempt - AuthProvider owns cross-tab auth event subscription lifecycle
    const unsubscribeLogin = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.AUTH_LOGIN, () => {
      void refetchCurrentUserFromBackend(true);
    });
    // lint: singleton-effect-exempt - AuthProvider owns cross-tab auth event subscription lifecycle
    const unsubscribeRefreshed = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED, () => {
      void refetchCurrentUserFromBackend();
    });
    // lint: singleton-effect-exempt - AuthProvider owns cross-tab auth event subscription lifecycle
    const unsubscribeLogout = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.AUTH_LOGOUT, () => {
      authRecoveryService.advanceGeneration();
      clearLocalAuthSession();
      authRecoveryService.setRecoveryEnabled(false);
      void navigate(ROUTES.LOGIN);
    });

    return () => {
      unsubscribeLogin();
      unsubscribeRefreshed();
      unsubscribeLogout();
    };
  }, [authRecoveryService, clearLocalAuthSession, navigate, refetchCurrentUserFromBackend]);
  useEffect(() => {
    if (location.pathname === ROUTES.LOGIN || isAuthExpired || !shouldRevalidateAuthOnRouteEntry(queryClient)) {
      return;
    }
    void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.AUTH_USER });
  }, [isAuthExpired, location.pathname, queryClient]);

  useEffect(() => {
    const invalidateAuthOnVisibilityChange = () => {
      if (
        document.visibilityState === "visible" &&
        location.pathname !== ROUTES.LOGIN &&
        authRecoveryService.getAuthRequiredSnapshot() === null
      ) {
        void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.AUTH_USER });
      }
    };

    // lint: singleton-effect-exempt - AuthProvider owns auth query visibility recovery for missed cross-tab events
    document.addEventListener("visibilitychange", invalidateAuthOnVisibilityChange);
    return () => {
      document.removeEventListener("visibilitychange", invalidateAuthOnVisibilityChange);
    };
  }, [authRecoveryService, location.pathname, queryClient]);

  useEffect(() => {
    if (location.pathname !== ROUTES.LOGIN) {
      loginRouteActionRef.current = null;
      return;
    }

    if (isLoading) {
      return;
    }

    if (loginRouteActionRef.current === "cleared") {
      return;
    }

    if (authStatus === AUTH_STATUS.AUTHENTICATED) {
      if (loginRouteActionRef.current === "redirected") {
        return;
      }
      loginRouteActionRef.current = "redirected";
      void navigate(ROUTES.ROOT, { replace: true });
      return;
    }

    loginRouteActionRef.current = "cleared";
    authRecoveryService.advanceGeneration();
    clearLocalAuthSession();
  }, [authRecoveryService, authStatus, clearLocalAuthSession, isLoading, location.pathname, navigate]);

  const loginMutation = useApiMutation<LoginResponse, unknown, BodyLoginAuthLoginPost>({
    mutationFn: (credentials: BodyLoginAuthLoginPost) => authService.login(credentials),
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "disabled" },
    onSuccess: (data) => {
      const redirect = loginOptionsRef.current.redirect ?? true;
      setLoginError(null);
      if (!data?.user) {
        setLoginError({ code: AUTH_ERROR_CODE.LOGIN_RESPONSE_INVALID });
        return;
      }

      authRecoveryService.advanceGeneration();
      authRecoveryService.setRecoveryEnabled(true);
      resetRefreshRetryCount();
      queryClient.setQueryData<UserResponse>(CACHE_KEYS.AUTH_USER, {
        ...data.user,
        session_expires_at: data.session_expires_at,
      });
      crossTabEventService.publish({ type: CROSS_TAB_EVENT_TYPE.AUTH_LOGIN, payload: {} });
      if (redirect) {
        loginRouteActionRef.current = "redirected";
        void navigate(resolveLoginRedirectTarget(loginOptionsRef.current));
      }
    },
    onError: (error) => {
      setLoginError(normalizeLoginError(error));
    },
  });

  const login = (credentials: BodyLoginAuthLoginPost, options?: LoginOptions) => {
    setLoginError(null);
    loginOptionsRef.current = { redirect: options?.redirect ?? true, redirectTo: options?.redirectTo };
    loginMutation.mutate(credentials);
  };

  const { logout, logoutAllDevices, completeLocalLogout, isLoggingOut, isLoggingOutAllDevices } = useAuthLogout({
    authRecoveryService,
    queryClient,
    navigate,
    clearLocalAuthSession,
    notificationActions,
    t,
  });

  const isAuthenticated = !!user;

  const contextValue: AuthContextValue = {
    user,
    authStatus,
    isAuthenticated,
    isLoading,
    login,
    logout,
    logoutAllDevices,
    completeLocalLogout,
    loginError,
    isLoggingIn: loginMutation.isPending,
    isLoggingOut,
    isLoggingOutAllDevices,
  };

  return <AuthContext.Provider value={contextValue}>{children}</AuthContext.Provider>;
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return context;
};
export const useOptionalAuth = (): Pick<AuthContextValue, "user"> => ({ user: useContext(AuthContext)?.user ?? null });
