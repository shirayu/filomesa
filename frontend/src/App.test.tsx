import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { render, screen, waitFor } from "@testing-library/react";
import { cleanup as pureCleanup, render as pureRender } from "@testing-library/react/pure";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { toast } from "sonner";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "@/App";
import { getProviderDetailsPath } from "@/constants/provider-details-routes";
import { ROUTES } from "@/constants/routes.gen";
import * as useAuthModule from "@/hooks/auth/useAuth";
import * as crossTabEventBus from "@/services/crossTabEventBus";
import { createMockUseAuth, mockAuthenticatedUser } from "@/test/mocks/auth";
import { trustedProviderId } from "@/types/semantic-types.gen";

const routerMockState = vi.hoisted(() => ({
  initialEntriesRef: { current: ["/"] satisfies string[] },
  mockNavigate: vi.fn(),
}));

const translationMock = vi.hoisted(() => ({
  t: vi.fn((key: string) => key),
}));

const routeComponentState = vi.hoisted(() => ({
  chatShouldThrow: false,
  layoutPending: false,
  layoutSuspender: Promise.resolve(),
  pagePending: false,
  pageSuspender: Promise.resolve(),
}));

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");

  const BrowserRouter = ({ children }: { children: ReactNode }) => (
    <actual.MemoryRouter initialEntries={routerMockState.initialEntriesRef.current}>{children}</actual.MemoryRouter>
  );

  return {
    ...actual,
    BrowserRouter,
    Navigate: ({ to, replace }: { to: string; replace?: boolean }) => (
      <div data-testid="navigate" data-to={to} data-replace={replace ? "true" : "false"} />
    ),
    useNavigate: () => routerMockState.mockNavigate,
  };
});

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: translationMock.t,
    i18n: { language: "en", changeLanguage: vi.fn(), getResource: vi.fn() },
  }),
}));

vi.mock("@/pages/login", () => ({
  LoginPage: () => <div>Login Page</div>,
}));

vi.mock("@/pages/chat", () => ({
  ChatPage: () => {
    if (routeComponentState.pagePending && routeComponentState.pageSuspender) {
      throw routeComponentState.pageSuspender;
    }
    if (routeComponentState.chatShouldThrow) {
      throw new Error("chat render raw secret");
    }
    return <div>Chat Page</div>;
  },
}));

vi.mock("@/pages/chat/history", () => ({
  ChatHistoryPage: () => <div>Chat History Page</div>,
}));

vi.mock("@/pages/admin/root", () => ({
  AdminDashboardPage: () => <div>Admin Dashboard Page</div>,
}));

vi.mock("@/pages/admin/users", () => ({
  UsersPage: () => <div>Admin Users Page</div>,
}));

vi.mock("@/pages/admin/api-keys", () => ({
  ApiKeysPage: () => <div>API Keys Page</div>,
}));

vi.mock("@/pages/admin/media/settings", () => ({
  AdminMediaSettingsPage: () => <div>Admin Media Settings Page</div>,
}));

vi.mock("@/pages/admin/llm-catalog", () => ({
  AdminLlmCatalogPage: () => <div>Admin LLM Catalog Page</div>,
}));

vi.mock("@/pages/admin/info", () => ({
  AdminInfoPage: () => <div>Admin Info Page</div>,
}));

vi.mock("@/pages/admin/chat-streaming-settings", () => ({
  AdminChatStreamingSettingsPage: () => <div>Admin Chat Streaming Settings Page</div>,
}));

vi.mock("@/pages/admin/maintenance-settings", () => ({
  AdminMaintenanceSettingsPage: () => <div>Admin Maintenance Settings Page</div>,
}));
vi.mock("@/pages/admin/system-info", () => ({
  AdminSystemInfoPage: () => <div>Admin System Information Page</div>,
}));

vi.mock("@/pages/admin/providers", () => ({
  ProvidersPage: () => <div>Providers Page</div>,
}));

vi.mock("@/features/providers/components/ProviderDetailsPage", () => ({
  ProviderDetailsPage: () => <div>Provider Details Page</div>,
}));

vi.mock("@/pages/admin/media/active", () => ({
  AdminMediaActivePage: () => <div>Admin Media Active Page</div>,
}));

vi.mock("@/pages/admin/media/orphans", () => ({
  AdminMediaOrphansPage: () => <div>Admin Media Orphans Page</div>,
}));

vi.mock("@/pages/admin/media/scan/root", () => ({
  AdminMediaScanRunsPage: () => <div>Admin Media Scan Runs Page</div>,
}));

vi.mock("@/pages/settings/root", () => ({
  SettingsPage: () => <div>Settings Page</div>,
}));

vi.mock("@/pages/settings/profile/root", () => ({
  SettingsProfilePage: () => <div>Settings Profile Page</div>,
}));

vi.mock("@/pages/settings/password/root", () => ({
  SettingsPasswordPage: () => <div>Settings Password Page</div>,
}));

vi.mock("@/pages/settings/sessions/root", () => ({
  SettingsSessionsPage: () => <div>Settings Sessions Page</div>,
}));

vi.mock("@/pages/settings/display/root", () => ({
  SettingsDisplayPage: () => <div>Settings Display Page</div>,
}));

vi.mock("@/pages/settings/chat/root", () => ({
  SettingsChatPage: () => <div>Settings Chat Page</div>,
}));

vi.mock("@/pages/settings/notifications/root", () => ({
  SettingsNotificationsPage: () => <div>Settings Notifications Page</div>,
}));

vi.mock("@/pages/settings/media/root", () => ({
  SettingsMediaPage: () => <div>Settings Media Page</div>,
}));

vi.mock("@/pages/media", () => ({
  MyMediaPage: () => <div>Media Page</div>,
}));

vi.mock("@/pages/models/root", () => ({
  ModelsPage: () => <div>Models Page</div>,
}));

vi.mock("@/pages/models/labels", () => ({
  ModelLabelsPage: () => <div>Model Labels Page</div>,
}));

vi.mock("@/pages/models/annotations/root", () => ({
  ModelCopyAnnotationsPage: () => <div>Model Copy Annotations Page</div>,
}));

vi.mock("@/pages/models/annotations/orphans", () => ({
  ModelOrphansAnnotationsPage: () => <div>Model Orphaned Annotations Page</div>,
}));

vi.mock("@/components/layout/MainLayout", async () => {
  const { NotificationBell } = await vi.importActual<typeof import("@/features/notifications/NotificationBell")>(
    "@/features/notifications/NotificationBell",
  );

  return {
    MainLayout: ({ children }: { children: ReactNode }) => {
      if (routeComponentState.layoutPending && routeComponentState.layoutSuspender) {
        throw routeComponentState.layoutSuspender;
      }
      return (
        <div data-testid="main-layout">
          <NotificationBell />
          {children}
        </div>
      );
    },
  };
});

vi.mock("@/components/ui/sonner", () => ({
  Toaster: () => <div data-testid="toaster">Toaster</div>,
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  AuthProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
  useAuth: vi.fn(),
}));

vi.mock("@/hooks/resources/ModelRuntimeProvider", () => ({
  ModelRuntimeProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
}));

vi.mock("@/hooks/useNotificationSettingsSync", () => ({
  NotificationSettingsSync: () => null,
}));

const mockUseAuth = vi.mocked(useAuthModule.useAuth);
const adminUser = { ...mockAuthenticatedUser, role: "admin" as const };

describe("App routing", () => {
  beforeEach(() => {
    routerMockState.initialEntriesRef.current = [ROUTES.ROOT];
    routerMockState.mockNavigate.mockReset();
    translationMock.t.mockReset();
    routeComponentState.chatShouldThrow = false;
    routeComponentState.layoutPending = false;
    routeComponentState.layoutSuspender = Promise.resolve();
    routeComponentState.pagePending = false;
    routeComponentState.pageSuspender = Promise.resolve();
    vi.mocked(toast.error).mockReset();
    mockUseAuth.mockReset();
    mockUseAuth.mockReturnValue(createMockUseAuth());
  });

  afterEach(() => {
    pureCleanup();
    vi.restoreAllMocks();
  });

  it("removes trailing slashes and replaces history entries", async () => {
    routerMockState.initialEntriesRef.current = [`${ROUTES.CHAT}/?filter=active#section`];
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }));

    render(<App />);

    await waitFor(() => {
      expect(routerMockState.mockNavigate).toHaveBeenCalledWith(`${ROUTES.CHAT}?filter=active#section`, {
        replace: true,
      });
    });
  });

  it("redirects unauthenticated users of protected routes to the login page", async () => {
    routerMockState.initialEntriesRef.current = [ROUTES.CHAT];
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: false }));

    render(<App />);

    const redirect = await screen.findByTestId("navigate");
    expect(redirect).toHaveAttribute("data-to", ROUTES.LOGIN);
    expect(redirect).toHaveAttribute("data-replace", "true");
  });

  it("keeps auth, layout-module, and page-module loading in their own display boundaries", async () => {
    routerMockState.initialEntriesRef.current = [ROUTES.CHAT];
    mockUseAuth.mockReturnValue(createMockUseAuth({ isLoading: true }));
    const { rerender } = render(<App />);
    expect(screen.getByText("common.states.loading")).toBeInTheDocument();
    expect(screen.queryByTestId("main-layout")).not.toBeInTheDocument();
    expect(screen.queryByText("Chat Page")).not.toBeInTheDocument();

    let resolveLayout: () => void = () => {};
    routeComponentState.layoutPending = true;
    routeComponentState.layoutSuspender = new Promise<void>((resolve) => {
      resolveLayout = resolve;
    });
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }));
    rerender(<App />);

    expect(await screen.findByRole("status")).toBeInTheDocument();
    expect(screen.queryByTestId("main-layout")).not.toBeInTheDocument();
    expect(screen.queryByText("Protected Content")).not.toBeInTheDocument();
    expect(screen.queryByText("Chat Page")).not.toBeInTheDocument();

    let resolvePage: () => void = () => {};
    routeComponentState.pagePending = true;
    routeComponentState.pageSuspender = new Promise<void>((resolve) => {
      resolvePage = resolve;
    });
    routeComponentState.layoutPending = false;
    resolveLayout();

    expect(await screen.findByTestId("main-layout")).toBeInTheDocument();
    const pageLoadingStatus = await screen.findByRole("status");
    expect(pageLoadingStatus).toHaveTextContent("common.states.loading");
    expect(screen.getByTestId("main-layout")).toContainElement(pageLoadingStatus);

    routeComponentState.pagePending = false;
    resolvePage();
    expect(await screen.findByText("Chat Page")).toBeInTheDocument();
  });

  it("redirects the root route to chat without loading a redirect page", async () => {
    routerMockState.initialEntriesRef.current = [ROUTES.ROOT];
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }));

    render(<App />);

    expect(await screen.findByTestId("navigate")).toHaveAttribute("data-to", ROUTES.CHAT);
  });

  describe("protected routes", () => {
    const protectedCases = [
      { path: ROUTES.CHAT, label: "Chat Page" },
      { path: `${ROUTES.CHAT}/session-42`, label: "Chat Page" },
      { path: ROUTES.CHAT_HISTORY, label: "Chat History Page" },
      { path: ROUTES.SETTINGS_ROOT, label: "Settings Page" },
      { path: ROUTES.SETTINGS_PROFILE_ROOT, label: "Settings Profile Page" },
      { path: ROUTES.SETTINGS_PASSWORD_ROOT, label: "Settings Password Page" },
      { path: ROUTES.SETTINGS_SESSIONS_ROOT, label: "Settings Sessions Page" },
      { path: ROUTES.SETTINGS_DISPLAY_ROOT, label: "Settings Display Page" },
      { path: ROUTES.SETTINGS_CHAT_ROOT, label: "Settings Chat Page" },
      { path: ROUTES.SETTINGS_NOTIFICATIONS_ROOT, label: "Settings Notifications Page" },
      { path: ROUTES.SETTINGS_MEDIA_ROOT, label: "Settings Media Page" },
      { path: getProviderDetailsPath(trustedProviderId("llama-swap")), label: "Provider Details Page" },
      { path: ROUTES.MODELS_ROOT, label: "Models Page" },
      { path: ROUTES.MODELS_LABELS, label: "Model Labels Page" },
      { path: ROUTES.MODELS_ANNOTATIONS_ROOT, label: "Model Copy Annotations Page" },
      { path: ROUTES.MODELS_ANNOTATIONS_ORPHANS, label: "Model Orphaned Annotations Page" },
    ] as const;

    it.each(protectedCases)("renders %s for authenticated users", async ({ path, label }) => {
      routerMockState.initialEntriesRef.current = [path];
      mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }));

      render(<App />);

      expect(await screen.findByText(label)).toBeInTheDocument();
    });
  });

  it("redirects the retired attachments settings route to Media", async () => {
    routerMockState.initialEntriesRef.current = [ROUTES.SETTINGS_ATTACHMENTS_ROOT];
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }));

    render(<App />);

    const redirect = await screen.findByTestId("navigate");
    expect(redirect).toHaveAttribute("data-to", ROUTES.SETTINGS_MEDIA_ROOT);
    expect(redirect).toHaveAttribute("data-replace", "true");
  });

  it("opens the notification center with App's production provider nesting", async () => {
    const user = userEvent.setup();
    routerMockState.initialEntriesRef.current = [ROUTES.CHAT];
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }));

    pureRender(<App />);

    expect(await screen.findByText("Chat Page")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "notifications.bell.label" }));

    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });

  it("routes render errors through the production runtime boundary and notification provider", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    routeComponentState.chatShouldThrow = true;
    routerMockState.initialEntriesRef.current = [ROUTES.CHAT];
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }));

    pureRender(<App />);

    expect(await screen.findByRole("alert")).toHaveTextContent("notifications.runtime.fallback");
    await waitFor(() => {
      expect(toast.error).toHaveBeenCalledWith("notifications.runtime.message", expect.anything());
    });
    expect(JSON.stringify(vi.mocked(toast.error).mock.calls)).not.toContain("chat render raw secret");
  });

  describe("admin routes", () => {
    const adminCases = [
      { path: ROUTES.ADMIN_ROOT, label: "Admin Dashboard Page" },
      { path: ROUTES.ADMIN_USERS, label: "Admin Users Page" },
      { path: ROUTES.ADMIN_API_KEYS, label: "API Keys Page" },
      { path: ROUTES.ADMIN_MEDIA_SETTINGS, label: "Admin Media Settings Page" },
      { path: ROUTES.ADMIN_LLM_CATALOG, label: "Admin LLM Catalog Page" },
      { path: ROUTES.ADMIN_INFO, label: "Admin Info Page" },
      { path: ROUTES.ADMIN_CHAT_STREAMING_SETTINGS, label: "Admin Chat Streaming Settings Page" },
      { path: ROUTES.ADMIN_MAINTENANCE_SETTINGS, label: "Admin Maintenance Settings Page" },
      { path: ROUTES.ADMIN_SYSTEM_INFO, label: "Admin System Information Page" },
      { path: ROUTES.ADMIN_MEDIA_ACTIVE, label: "Admin Media Active Page" },
      { path: ROUTES.ADMIN_MEDIA_ORPHANS, label: "Admin Media Orphans Page" },
      { path: ROUTES.ADMIN_MEDIA_SCAN_ROOT, label: "Admin Media Scan Runs Page" },
    ] as const;

    it.each(adminCases)("renders %s for admin users", async ({ path, label }) => {
      routerMockState.initialEntriesRef.current = [path];
      mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: adminUser }));

      render(<App />);

      expect(await screen.findByText(label)).toBeInTheDocument();
    });

    it("redirects admin media root to the orphans tab", async () => {
      routerMockState.initialEntriesRef.current = [ROUTES.ADMIN_MEDIA_ROOT];
      mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: adminUser }));

      render(<App />);

      const redirect = await screen.findByTestId("navigate");
      expect(redirect).toHaveAttribute("data-to", ROUTES.ADMIN_MEDIA_ORPHANS);
      expect(redirect).toHaveAttribute("data-replace", "true");
    });
  });
});

describe("App cross-tab composition", () => {
  beforeEach(() => {
    routerMockState.initialEntriesRef.current = [ROUTES.ROOT];
    mockUseAuth.mockReset();
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockAuthenticatedUser }));
  });

  afterEach(() => {
    pureCleanup();
    vi.restoreAllMocks();
  });

  // The canonical composition is one app-global CrossTabEventProvider; a second Provider is a
  // misconfiguration that only the dev-mode duplicate-registration warning would surface.
  it("mounts exactly one CrossTabEventProvider service registration", async () => {
    const register = vi.spyOn(crossTabEventBus, "registerCrossTabEventService");

    render(<App />);
    await screen.findByTestId("navigate");

    expect(register).toHaveBeenCalledTimes(1);
    expect(register).toHaveBeenCalledWith(
      expect.objectContaining({
        publish: expect.any(Function),
        subscribe: expect.any(Function),
        close: expect.any(Function),
      }),
    );
  });
});

describe("App model-lease Manager placement", () => {
  // The app-global ModelLeaseManager (ModelRuntimeProvider -> ModelControlProvider) must be
  // mounted once above the router's Routes so route changes never remount its renewal/release
  // lifecycle. A per-route Provider is the pre-cutover placement bug this guards against.
  it("mounts ModelRuntimeProvider exactly once in App.tsx and never inside AppRoutes.tsx", () => {
    const appSource = readFileSync(resolve(process.cwd(), "frontend/src/App.tsx"), "utf-8");
    const appRoutesSource = readFileSync(resolve(process.cwd(), "frontend/src/AppRoutes.tsx"), "utf-8");

    expect(appSource.match(/<ModelRuntimeProvider>/g)).toHaveLength(1);
    expect(appSource.match(/<\/ModelRuntimeProvider>/g)).toHaveLength(1);
    expect(appRoutesSource).not.toContain("ModelRuntimeProvider");
  });
});
