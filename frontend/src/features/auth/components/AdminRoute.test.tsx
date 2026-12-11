import { screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import * as useAuthModule from "@/hooks/auth/useAuth";
import { createMockUseAuth, mockAuthenticatedUser } from "@/test/mocks/auth";
import { render } from "@/test/utils/test-utils";
import { AdminRoute } from "./AdminRoute";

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
    useLocation: () => ({ pathname: "/admin/media", search: "?tab=x", hash: "#section" }),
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

describe("AdminRoute", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("displays loading message while auth is loading", () => {
    mockUseAuth.mockReturnValue(createMockUseAuth({ isLoading: true }));

    render(
      <AdminRoute>
        <div>Admin Content</div>
      </AdminRoute>,
    );

    expect(screen.getByText("common.states.loading")).toBeInTheDocument();
    expect(translationMock.t).toHaveBeenCalledWith("common.states.loading");
  });

  it("redirects unauthenticated users to login", () => {
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: false }));

    render(
      <AdminRoute>
        <div>Admin Content</div>
      </AdminRoute>,
    );

    const redirect = screen.getByTestId("navigate");
    expect(redirect).toHaveAttribute("data-to", ROUTES.LOGIN);
    expect(redirect).toHaveAttribute("data-replace", "true");
    expect(redirect).toHaveAttribute(
      "data-state",
      JSON.stringify({ from: { pathname: "/admin/media", search: "?tab=x", hash: "#section" } }),
    );
  });

  it("redirects authenticated non-admin users to root without return-to state", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        isAuthenticated: true,
        user: mockAuthenticatedUser,
      }),
    );

    render(
      <AdminRoute>
        <div>Admin Content</div>
      </AdminRoute>,
    );

    const redirect = screen.getByTestId("navigate");
    expect(redirect).toHaveAttribute("data-to", ROUTES.ROOT);
    expect(redirect).toHaveAttribute("data-replace", "true");
    expect(redirect).not.toHaveAttribute("data-state");
  });

  it("wraps content with UserSettingProvider for admins", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        authStatus: "authenticated",
        isAuthenticated: true,
        user: { ...mockAuthenticatedUser, role: "admin" },
      }),
    );

    render(
      <AdminRoute>
        <div>Admin Content</div>
      </AdminRoute>,
    );

    expect(screen.getByTestId("user-setting-provider")).toBeInTheDocument();
    expect(screen.getByText("Admin Content")).toBeInTheDocument();
  });

  it("keeps admin content mounted and shows login overlay when auth is expired", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        authStatus: "expired",
        isAuthenticated: true,
        user: { ...mockAuthenticatedUser, role: "admin" },
      }),
    );

    render(
      <AdminRoute>
        <div>Admin Content</div>
      </AdminRoute>,
    );

    expect(screen.queryByTestId("navigate")).not.toBeInTheDocument();
    expect(screen.getByText("Admin Content")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("auth.sessionExpired.title")).toBeInTheDocument();
  });
});
