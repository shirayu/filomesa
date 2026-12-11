import { vi } from "vitest";
import type { AuthContextValue } from "@/hooks/auth/useAuth";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { AUTH_STATUS, type AuthStatus } from "@/types/api/contracts.gen";
import type { UserResponse } from "@/types/api/types.gen";

/**
 * Mock for useAuth hook
 */
export const createMockUseAuth = (overrides: Partial<AuthContextValue> = {}): AuthContextValue => {
  const isAuthenticated = Boolean(overrides.isAuthenticated);
  const authStatus: AuthStatus =
    overrides.authStatus === AUTH_STATUS.AUTHENTICATED || overrides.authStatus === AUTH_STATUS.UNAUTHENTICATED
      ? overrides.authStatus
      : isAuthenticated
        ? AUTH_STATUS.AUTHENTICATED
        : AUTH_STATUS.UNAUTHENTICATED;

  return {
    login: vi.fn(),
    logout: vi.fn(),
    logoutAllDevices: vi.fn(),
    completeLocalLogout: vi.fn(),
    isLoggingIn: false,
    isLoggingOut: false,
    isLoggingOutAllDevices: false,
    loginError: null,
    user: null,
    isAuthenticated,
    authStatus,
    isLoading: false,
    ...overrides,
  };
};

/**
 * Mock authenticated user
 */
export const mockAuthenticatedUser: UserResponse = {
  id: buildUserId("1"),
  username: "testuser",
  email: "test@example.com",
  role: "user",
  is_active: true,
};

/**
 * Mock authentication error
 */
export const mockAuthError = new Error("Authentication failed");

/**
 * Mock API response error
 */
export const mockApiResponseError = {
  detail: "Invalid username or password",
  error_code: "error.auth.invalidCredentials",
  category: "auth",
  timestamp: "2025-09-28T23:13:50.853339+00:00",
};
