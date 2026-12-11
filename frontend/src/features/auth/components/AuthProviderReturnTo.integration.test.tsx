import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter, Route, Routes, useLocation, useNavigationType } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { AuthProvider } from "@/hooks/auth/useAuth";
import i18n from "@/lib/i18n";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import type { UserResponse } from "@/types/api/types.gen";
import { AdminRoute } from "./AdminRoute";
import { LoginForm } from "./LoginForm";
import { ProtectedRoute } from "./ProtectedRoute";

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

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: vi.fn(),
    subscribe: vi.fn(() => () => undefined),
  },
}));

const createUser = (role: "user" | "admin" = "user"): UserResponse => ({
  id: buildUserId("test-user-id"),
  username: "test",
  email: "test@example.com",
  role,
  is_active: true,
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
});

const LocationProbe = () => {
  const location = useLocation();
  const navigationType = useNavigationType();

  return (
    <output
      data-testid="location-probe"
      data-pathname={location.pathname}
      data-search={location.search}
      data-hash={location.hash}
      data-navigation-type={navigationType}
    />
  );
};

const renderAppAt = (initialPath: string) => {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false }, queries: { retry: false } },
  });

  return render(
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[initialPath]}>
          <LocationProbe />
          <AuthProvider>
            <Routes>
              <Route path="/login" element={<LoginForm />} />
              <Route path="/" element={<div>Root Page</div>} />
              <Route
                path="/protected"
                element={
                  <ProtectedRoute>
                    <div>Protected Content</div>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/admin"
                element={
                  <AdminRoute>
                    <div>Admin Content</div>
                  </AdminRoute>
                }
              />
            </Routes>
          </AuthProvider>
        </MemoryRouter>
      </QueryClientProvider>
    </I18nextProvider>,
  );
};

describe("AuthProvider return-to routing", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.clearAllMocks();
    authRecoveryService.resetForTesting();
    vi.mocked(authService.getCurrentUser).mockRejectedValue({ status: 401 });
  });

  it("returns to the originally requested protected page, preserving query and hash, after login", async () => {
    const loggedInUser = createUser();
    vi.mocked(authService.login).mockImplementation(async () => {
      vi.mocked(authService.getCurrentUser).mockResolvedValue(loggedInUser);
      return {
        user: loggedInUser,
        session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
      };
    });
    const user = userEvent.setup();

    renderAppAt("/protected?tab=x#section");

    expect(await screen.findByRole("button", { name: /login/i })).toBeInTheDocument();
    const locationProbe = screen.getByTestId("location-probe");
    expect(locationProbe).toHaveAttribute("data-pathname", "/login");
    expect(locationProbe).toHaveAttribute("data-navigation-type", "REPLACE");

    await user.type(screen.getByLabelText("Username"), "alice");
    await user.type(screen.getByLabelText("Password"), "secret");
    await user.click(await screen.findByRole("button", { name: /login/i }));

    await waitFor(() => expect(screen.getByText("Protected Content")).toBeInTheDocument());
    expect(locationProbe).toHaveAttribute("data-pathname", "/protected");
    expect(locationProbe).toHaveAttribute("data-search", "?tab=x");
    expect(locationProbe).toHaveAttribute("data-hash", "#section");
    expect(locationProbe).toHaveAttribute("data-navigation-type", "PUSH");
    expect(screen.queryByRole("button", { name: /login/i })).not.toBeInTheDocument();
  });

  it("falls back to the root page for an authenticated non-admin bounced from AdminRoute", async () => {
    vi.mocked(authService.getCurrentUser).mockResolvedValue(createUser("user"));

    renderAppAt("/admin");

    expect(await screen.findByText("Root Page")).toBeInTheDocument();
  });
});
