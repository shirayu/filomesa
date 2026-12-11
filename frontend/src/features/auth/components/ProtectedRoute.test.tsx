import { screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import * as useAuthModule from "@/hooks/auth/useAuth";
import { createMockUseAuth, mockAuthenticatedUser } from "@/test/mocks/auth";
import { render } from "@/test/utils/test-utils";
import { ProtectedRoute } from "./ProtectedRoute";

const translationMock = vi.hoisted(() => ({
  t: vi.fn((key: string) => key),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: translationMock.t,
    i18n: { language: "en", changeLanguage: vi.fn(), getResource: vi.fn() },
  }),
  initReactI18next: { type: "3rdParty", init: vi.fn() },
  I18nextProvider: ({ children }: { children: React.ReactNode }) => children,
}));

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    useLocation: () => ({ pathname: "/protected", search: "?tab=x", hash: "#section" }),
    Navigate: ({ to, replace, state }: { to: string; replace?: boolean; state?: unknown }) => (
      <div
        data-testid="navigate"
        data-to={to}
        data-replace={replace ? "true" : "false"}
        data-state={JSON.stringify(state)}
      />
    ),
  };
});

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  UserSettingProvider: ({ children }: { children: ReactNode }) => (
    <div data-testid="user-setting-provider">{children}</div>
  ),
}));

vi.mock("@/hooks/useNotificationSettingsSync", () => ({
  NotificationSettingsSync: () => null,
}));

const mockUseAuth = vi.mocked(useAuthModule.useAuth);

describe("ProtectedRoute", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("displays loading message while auth is loading", () => {
    mockUseAuth.mockReturnValue(createMockUseAuth({ isLoading: true }));

    render(
      <ProtectedRoute>
        <div>Protected Content</div>
      </ProtectedRoute>,
    );

    expect(screen.getByText("common.states.loading")).toBeInTheDocument();
    expect(translationMock.t).toHaveBeenCalledWith("common.states.loading");
  });

  it("redirects unauthenticated users to login", () => {
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: false }));

    render(
      <ProtectedRoute>
        <div>Protected Content</div>
      </ProtectedRoute>,
    );

    const redirect = screen.getByTestId("navigate");
    expect(redirect).toHaveAttribute("data-to", ROUTES.LOGIN);
    expect(redirect).toHaveAttribute("data-replace", "true");
    expect(redirect).toHaveAttribute(
      "data-state",
      JSON.stringify({ from: { pathname: "/protected", search: "?tab=x", hash: "#section" } }),
    );
  });

  it("shows error message when admin is required but user is not admin", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        isAuthenticated: true,
        user: mockAuthenticatedUser,
      }),
    );

    render(
      <ProtectedRoute requireAdmin>
        <div>Protected Content</div>
      </ProtectedRoute>,
    );

    expect(screen.getByText("error.auth.loginResponseInvalid")).toBeInTheDocument();
  });

  it("wraps content with UserSettingProvider for authenticated users", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        authStatus: "authenticated",
        isAuthenticated: true,
        user: mockAuthenticatedUser,
      }),
    );

    render(
      <ProtectedRoute>
        <div>Protected Content</div>
      </ProtectedRoute>,
    );

    expect(screen.getByTestId("user-setting-provider")).toBeInTheDocument();
    expect(screen.getByText("Protected Content")).toBeInTheDocument();
  });

  it("renders content when admin is required and user is admin", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        authStatus: "authenticated",
        isAuthenticated: true,
        user: { ...mockAuthenticatedUser, role: "admin" },
      }),
    );

    render(
      <ProtectedRoute requireAdmin>
        <div>Protected Content</div>
      </ProtectedRoute>,
    );

    expect(screen.getByTestId("user-setting-provider")).toBeInTheDocument();
    expect(screen.getByText("Protected Content")).toBeInTheDocument();
  });

  it("keeps protected content mounted and shows login overlay when auth is expired", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        authStatus: "expired",
        isAuthenticated: true,
        user: mockAuthenticatedUser,
      }),
    );

    render(
      <ProtectedRoute>
        <div>Protected Content</div>
      </ProtectedRoute>,
    );

    expect(screen.queryByTestId("navigate")).not.toBeInTheDocument();
    expect(screen.getByText("Protected Content")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("auth.sessionExpired.title")).toBeInTheDocument();
  });
});
