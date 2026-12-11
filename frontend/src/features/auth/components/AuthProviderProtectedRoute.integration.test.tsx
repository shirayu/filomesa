import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import type { UserResponse } from "@/types/api/types.gen";
import {
  AUTH_OVERLAY_TEST_CASE_TIMEOUT_MS,
  AUTH_OVERLAY_TEST_TIMEOUT_MS,
  createUser,
  renderProtectedAuthTree,
} from "./authProviderProtectedRoute.testUtils";

vi.mock("@/hooks/auth/authService", () => ({
  authService: {
    refreshToken: vi.fn(),
    clearAuth: vi.fn(),
    getCurrentUser: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
  },
}));

// A file-local recovery service instance keeps this integration test decoupled
// from the process-local singleton while still exercising the real
// marker/subscription semantics instead of a hand-rolled duplicate.
vi.mock("@/hooks/auth/authRecoveryService", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/hooks/auth/authRecoveryService")>();
  return { ...actual, authRecoveryService: actual.createAuthRecoveryService() };
});

vi.mock("@/hooks/useNotificationSettingsSync", () => ({
  NotificationSettingsSync: () => null,
}));

// This integration test exercises AuthProvider/ProtectedRoute wiring, not
// cross-tab transport. The real crossTabEventBus service resolves to a
// process-wide BroadcastChannel with a fixed channel name once a
// CrossTabEventProvider registers one, which would let concurrently running
// Vitest worker threads deliver AUTH_LOGIN/AUTH_REFRESHED/AUTH_LOGOUT
// envelopes into this test's AuthProvider from unrelated instances.
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: vi.fn(),
    subscribe: vi.fn(() => () => undefined),
  },
}));

describe("AuthProvider with ProtectedRoute", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.clearAllMocks();
    authRecoveryService.resetForTesting();
    vi.mocked(authService.getCurrentUser).mockImplementation(async () => createUser());
    vi.mocked(authService.login).mockResolvedValue({
      user: createUser(),
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });
  });

  it(
    "keeps protected content mounted and restores it after overlay login",
    async () => {
      renderProtectedAuthTree();

      expect(await screen.findByText("Protected Content")).toBeInTheDocument();

      await act(async () => {
        authRecoveryService.requireAuth(new Error("expired"));
      });

      expect(
        await screen.findByRole("dialog", undefined, { timeout: AUTH_OVERLAY_TEST_TIMEOUT_MS }),
      ).toBeInTheDocument();
      const dialog = screen.getByRole("dialog");
      const dialogContent = within(dialog);
      const usernameInput = await dialogContent.findByLabelText("Username");
      const passwordInput = await dialogContent.findByLabelText("Password");
      const submitButton = await dialogContent.findByRole("button", { name: "Login and continue" });
      expect(screen.getByText("Protected Content")).toBeInTheDocument();

      fireEvent.change(usernameInput, { target: { value: "alice" } });
      fireEvent.change(passwordInput, { target: { value: "secret" } });
      fireEvent.click(submitButton);

      await waitFor(
        () => {
          expect(authService.login).toHaveBeenCalledWith({ username: "alice", password: "secret" });
        },
        { timeout: AUTH_OVERLAY_TEST_TIMEOUT_MS },
      );
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
      expect(screen.getByText("Protected Content")).toBeInTheDocument();
      expect(authService.refreshToken).not.toHaveBeenCalled();
    },
    AUTH_OVERLAY_TEST_CASE_TIMEOUT_MS,
  );

  it(
    "keeps expired protected content stable when auth queries are invalidated",
    async () => {
      const { queryClient } = renderProtectedAuthTree();

      expect(await screen.findByText("Protected Content")).toBeInTheDocument();

      await act(async () => {
        authRecoveryService.requireAuth(new Error("expired"));
      });

      expect(
        await screen.findByRole("dialog", undefined, { timeout: AUTH_OVERLAY_TEST_TIMEOUT_MS }),
      ).toBeInTheDocument();
      vi.mocked(authService.getCurrentUser).mockClear();
      vi.mocked(authService.getCurrentUser).mockRejectedValue({ status: 401 });

      await act(async () => {
        await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.AUTH_USER });
      });

      expect(authService.getCurrentUser).not.toHaveBeenCalled();
      expect(screen.getByText("Protected Content")).toBeInTheDocument();
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    },
    AUTH_OVERLAY_TEST_CASE_TIMEOUT_MS,
  );

  it(
    "does not refetch auth on focus while expired overlay is shown",
    async () => {
      renderProtectedAuthTree();

      expect(await screen.findByText("Protected Content")).toBeInTheDocument();

      await act(async () => {
        authRecoveryService.requireAuth(new Error("expired"));
      });

      expect(
        await screen.findByRole("dialog", undefined, { timeout: AUTH_OVERLAY_TEST_TIMEOUT_MS }),
      ).toBeInTheDocument();
      vi.mocked(authService.getCurrentUser).mockClear();
      vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");

      act(() => {
        document.dispatchEvent(new Event("visibilitychange"));
      });

      expect(authService.getCurrentUser).not.toHaveBeenCalled();
      expect(screen.getByText("Protected Content")).toBeInTheDocument();
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    },
    AUTH_OVERLAY_TEST_CASE_TIMEOUT_MS,
  );

  it(
    "shows overlay login even when auth-required is raised before AuthProvider subscribes",
    async () => {
      await act(async () => {
        authRecoveryService.requireAuth(new Error("expired-before-mount"));
      });

      renderProtectedAuthTree();

      expect(await screen.findByText("Protected Content")).toBeInTheDocument();
      expect(
        await screen.findByRole("dialog", undefined, { timeout: AUTH_OVERLAY_TEST_TIMEOUT_MS }),
      ).toBeInTheDocument();
    },
    AUTH_OVERLAY_TEST_CASE_TIMEOUT_MS,
  );

  it(
    "shows overlay login when auth-required is raised immediately after render without awaiting effects",
    async () => {
      renderProtectedAuthTree();

      // No awaited boundary before requireAuth: the marker store must make the
      // transition visible regardless of Provider subscription timing.
      act(() => {
        authRecoveryService.requireAuth(new Error("expired-during-mount"));
      });

      expect(
        await screen.findByRole("dialog", undefined, { timeout: AUTH_OVERLAY_TEST_TIMEOUT_MS }),
      ).toBeInTheDocument();
      expect(screen.getByText("Protected Content")).toBeInTheDocument();
    },
    AUTH_OVERLAY_TEST_CASE_TIMEOUT_MS,
  );

  it(
    "shows overlay login when refresh cookie is missing and /me only proves the old session is alive",
    async () => {
      const { queryClient } = renderProtectedAuthTree();
      expect(await screen.findByText("Protected Content")).toBeInTheDocument();
      vi.mocked(authService.refreshToken).mockRejectedValue({
        detail: null,
        error_id: "11111111-1111-4111-8111-111111111111",
        error_code: "error.auth.tokenMissing",
        category: "auth",
        status: 401,
      });
      vi.mocked(authService.getCurrentUser).mockImplementation(async () => {
        const cachedUser = queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER);
        if (!cachedUser) {
          throw new Error("expected a cached user");
        }
        return { ...cachedUser };
      });

      await act(async () => {
        await authRecoveryService.recover(queryClient);
      });

      expect(
        await screen.findByRole("dialog", undefined, { timeout: AUTH_OVERLAY_TEST_TIMEOUT_MS }),
      ).toBeInTheDocument();
      expect(screen.getByText("Protected Content")).toBeInTheDocument();
    },
    AUTH_OVERLAY_TEST_CASE_TIMEOUT_MS,
  );
});
