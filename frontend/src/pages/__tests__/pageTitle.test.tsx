import { render, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiKeysPage } from "@/pages/admin/api-keys";
import { AdminDashboardPage } from "@/pages/admin/root";
import { UsersPage } from "@/pages/admin/users";
import { ChatHistoryPage } from "@/pages/chat/history";
import { LoginPage } from "@/pages/login";
import { SettingsPage } from "@/pages/settings/root";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";

vi.mock("@/types/api/sdk.gen", () => ({
  getMeApiUsersMeGet: vi.fn().mockResolvedValue({
    data: {
      id: "1",
      username: "testuser",
      email: "test@example.com",
      role: "admin",
      is_active: true,
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    },
  }),
  getStatusApiStatusGet: vi.fn().mockResolvedValue({
    data: {
      status: "healthy",
      database: { connected: true, health: "ok" },
    },
  }),
}));

// Mock dependencies
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
    i18n: { language: "en", changeLanguage: vi.fn() },
  }),
}));

vi.mock("react-router", () => ({
  Link: ({ children, to }: { children: ReactNode; to: string }) => <span data-to={to}>{children}</span>,
  useLocation: () => ({ pathname: "/admin/info" }),
  useNavigate: () => vi.fn(),
  useParams: () => ({}),
  useSearchParams: () => [new URLSearchParams(), vi.fn()],
}));

vi.mock("@tanstack/react-query", () => ({
  useQueryClient: () => ({
    invalidateQueries: vi.fn(),
  }),
  useQuery: () => ({
    data: null,
    isLoading: false,
    error: null,
  }),
  useMutation: () => ({
    mutate: vi.fn(),
    isPending: false,
  }),
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => ({
    user: { id: "1", username: "testuser", role: "admin" },
    isAuthenticated: true,
  }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: {
      ...USER_SETTING_DEFAULTS,
      settings: {
        ...USER_SETTING_DEFAULTS.settings,
        display: { timezone: "localtime" as const },
        chat: {
          ...USER_SETTING_DEFAULTS.settings.chat,
          auto_title_generation_enabled: false,
          auto_title_generation_prompt: "",
          auto_multiple_title_generation_prompt: "",
          auto_multiple_title_generation_max_tokens: 2000,
          title_generation_context_max_chars: 3000,
          show_generation_time: true,
          keep_generation_time_after_completion: false,
          show_session_message_count: false,
          show_session_preview: false,
        },
        notifications: {
          notification_settings: {
            show_success_toasts: true,
            show_info_toasts: true,
            record_success_history: false,
            record_info_history: false,
            workflow_notifications_enabled: true,
            save_error_context: true,
            history_max_items: 50,
          },
        },
      },
    },
    syncSetting: vi.fn(),
    reloadSetting: vi.fn(),
    enqueueChatModelViewPatch: vi.fn(),
    isLoading: false,
  }),
}));

vi.mock("@/hooks/resources/useSettings", () => ({
  useSystemSettings: () => ({
    data: null,
    isLoading: false,
    error: null,
  }),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({
    selectedModel: null,
  }),
}));

vi.mock("@/hooks/api/useUsers", () => ({
  useUsers: () => ({
    data: { users: [], total: 0, total_pages: 0 },
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
  useCreateUser: () => ({
    mutate: vi.fn(),
    isPending: false,
  }),
  useUpdateUser: () => ({
    mutate: vi.fn(),
    isPending: false,
  }),
  useDeleteUser: () => ({
    mutate: vi.fn(),
    isPending: false,
  }),
}));

vi.mock("@/hooks/api/useApiKeys", () => ({
  useApiKeys: () => ({
    data: { api_keys: [] },
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
  useAllApiKeys: () => ({
    data: { api_keys: [] },
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  }),
  useCreateApiKey: () => ({
    mutate: vi.fn(),
    isPending: false,
  }),
  useDeactivateApiKey: () => ({
    mutate: vi.fn(),
    isPending: false,
  }),
  useApiKeyScopes: () => ({
    data: { scopes: ["user", "admin"] },
    isLoading: false,
  }),
}));

vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  usePagedChatSessionList: () => ({
    sessions: [],
    isLoading: false,
    isFetching: false,
    error: null,
    totalCount: 0,
  }),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    formatDisplay: (date: string) => date,
  }),
}));

vi.mock("@/hooks/useGlobalSearch", () => ({
  useGlobalSearch: () => ({ openSearch: vi.fn() }),
}));

vi.mock("@/hooks/useTempChatNavigationGuard", () => ({
  useTempChatNavigationGuard: () => ({
    confirmNavigation: (action: () => void) => action(),
  }),
}));

describe("Page Title Integration Tests", () => {
  let originalTitle: string;

  beforeEach(() => {
    originalTitle = document.title;
  });

  afterEach(() => {
    document.title = originalTitle;
  });

  it("should set title for LoginPage", async () => {
    render(<LoginPage />);
    await waitFor(() => {
      expect(document.title).toBe("auth.login.title");
    });
  });

  it("should set title for ChatHistoryPage", async () => {
    render(<ChatHistoryPage />);
    await waitFor(() => {
      expect(document.title).toBe("chat.sessions.title");
    });
  });

  it("should set title for SettingsPage", async () => {
    render(<SettingsPage />);
    await waitFor(() => {
      expect(document.title).toBe("userSettings.title");
    });
  });

  it("should set title for AdminDashboardPage", async () => {
    render(<AdminDashboardPage />);
    await waitFor(() => {
      expect(document.title).toBe("admin.dashboard.title");
    });
  });

  it("should set title for UsersPage", async () => {
    render(<UsersPage />);
    await waitFor(() => {
      expect(document.title).toBe("users.title");
    });
  });

  it("should set title for ApiKeysPage", async () => {
    render(<ApiKeysPage />);
    await waitFor(() => {
      expect(document.title).toBe("navigation.apiKeys");
    });
  });

  it("should keep the title on unmount to avoid a flash during page transitions", async () => {
    const { unmount } = render(<LoginPage />);
    await waitFor(() => {
      expect(document.title).toBe("auth.login.title");
    });

    unmount();
    expect(document.title).toBe("auth.login.title");
  });
});
