import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import type { UserResponse } from "@/types/api/types.gen";

vi.mock("@/hooks/auth/authService", () => ({
  authService: {
    refreshToken: vi.fn(),
    getCurrentUser: vi.fn(),
  },
}));

vi.mock("@/hooks/auth/refreshLockService", () => ({
  refreshLockService: {
    runExclusive: vi.fn((callback: (context: { acquired: boolean; acquiredAfterWait: boolean }) => unknown) =>
      callback({ acquired: true, acquiredAfterWait: false }),
    ),
  },
}));

const user: UserResponse = {
  id: buildUserId("user-1"),
  username: "test-user",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
};

describe("refresh failure while the session is still valid", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authRecoveryService.resetForTesting();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  const authFailure = (errorCode: "error.auth.tokenMissing" | "error.auth.tokenInvalid") => ({
    detail: null,
    error_id: "11111111-1111-4111-8111-111111111111",
    error_code: errorCode,
    category: "auth",
    status: 401,
  });

  it.each(["error.auth.tokenMissing", "error.auth.tokenInvalid"] as const)(
    "requires auth when %s fails refresh and /me reports an unchanged expiry",
    async (errorCode) => {
      vi.useFakeTimers();
      const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
      queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
      const authRequiredListener = vi.fn();
      const authRecoveredListener = vi.fn();
      authRecoveryService.subscribeAuthRequired(authRequiredListener);
      authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
      vi.mocked(authService.refreshToken).mockRejectedValue(authFailure(errorCode));
      vi.mocked(authService.getCurrentUser).mockResolvedValue({ ...user });

      const recovery = authRecoveryService.recover(queryClient);
      await Promise.resolve();
      await vi.advanceTimersByTimeAsync(150);

      await expect(recovery).resolves.toEqual({ status: "auth-required" });
      expect(authRequiredListener).toHaveBeenCalledOnce();
      expect(authRecoveredListener).not.toHaveBeenCalled();
    },
  );

  it("requires auth when tokenMissing fails refresh and /me is unauthorized", async () => {
    vi.useFakeTimers();
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue(authFailure("error.auth.tokenMissing"));
    vi.mocked(authService.getCurrentUser).mockRejectedValue({ status: 401 });

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await vi.advanceTimersByTimeAsync(150);

    await expect(recovery).resolves.toEqual({ status: "auth-required" });
  });
});
