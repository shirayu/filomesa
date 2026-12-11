import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import {
  AUTH_OVERLAY_TEST_CASE_TIMEOUT_MS,
  AUTH_OVERLAY_TEST_TIMEOUT_MS,
  createUser,
  renderProtectedAuthTree,
} from "./authProviderProtectedRoute.testUtils";

// Regression scenario for the bus-proxy consumption contract in
// docs/cross-cutting/multi-tab.md (a fixed-name BroadcastChannel singleton
// must be consumed through crossTabEventBus, never imported directly).
//
// A single auth-overlay case is insufficient to reproduce the original leak
// (verified by reduction experiment: 0/20 rounds). A second AuthProvider
// lifecycle in the same describe block widens the overlap between Vitest
// worker_threads, letting a fixed-name BroadcastChannel event from another
// worker's AuthProvider clear this one's auth-required marker before the
// fix (3/20 rounds pre-fix, 0/20 post-fix, both at 4-file concurrency).
//
// This scenario must run through multiple physical test-file wrappers
// (authOverlayCrossTabIsolation.parallel-*.test.tsx) with the threads pool
// and file parallelism enabled: Vitest schedules each file onto its own
// worker_thread, and it's the same fixed-name BroadcastChannel that several
// concurrently running worker_threads open which reproduces the leak. A
// single file with several `it` blocks runs on one thread and cannot
// reproduce it.
//
// This module intentionally mirrors a subset of
// AuthProviderProtectedRoute.integration.test.tsx's mocks/fixtures; keep the
// two in sync if that file's setup changes.
//
// Scope note: this tree does not mount CrossTabEventProvider and does not
// mock @/services/crossTabEventBus, so post-fix crossTabEventService.publish/
// subscribe resolve to a no-op (no instance is ever registered). The 0/20
// post-fix pass rate demonstrates that useAuth.tsx no longer reaches the
// process-wide singleton directly. Isolation between two concurrently
// registered CrossTabEventProvider-scoped instances is intentionally not a
// property here: the canonical composition is one app-global Provider
// (App.test.tsx pins the single service registration, and the bus surfaces a
// duplicate registration with a development-only warning).

vi.mock("@/hooks/auth/authService", () => ({
  authService: {
    refreshToken: vi.fn(),
    clearAuth: vi.fn(),
    getCurrentUser: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
  },
}));

vi.mock("@/hooks/auth/authRecoveryService", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/hooks/auth/authRecoveryService")>();
  return { ...actual, authRecoveryService: actual.createAuthRecoveryService() };
});

vi.mock("@/hooks/useNotificationSettingsSync", () => ({
  NotificationSettingsSync: () => null,
}));

export const defineAuthOverlayCrossTabIsolationScenario = (): void => {
  describe("AuthProvider overlay stays isolated under concurrent cross-tab traffic", () => {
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
  });
};
