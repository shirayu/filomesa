import { render, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ChatPage } from "@/pages/chat";

// Mock all dependencies
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
    i18n: { language: "en", changeLanguage: vi.fn() },
  }),
}));

vi.mock("react-router", () => ({
  useLocation: () => ({ pathname: window.location.pathname }),
  useNavigate: () => vi.fn(),
  useParams: () => ({ id: undefined }),
  useSearchParams: () => [new URLSearchParams()],
}));

vi.mock("@/hooks/useMobileNavigation", () => ({
  useMobileNavigation: () => ({
    openNavigation: vi.fn(),
    registerOpen: vi.fn(),
  }),
}));

vi.mock("@/hooks/useMobileParameters", () => ({
  useMobileParameters: () => ({
    registerToggle: vi.fn(),
  }),
}));

vi.mock("@/hooks/useTempChatReset", () => ({
  useTempChatReset: () => ({
    registerResetHandler: vi.fn(),
  }),
}));

const mockStateValues = {
  isLoadingHistory: false,
  presentationStatus: "ready",
  isSwitchIndicatorTextVisible: false,
  loadingLabel: "common.states.loading",
  workflowInteractions: [],
  handleWorkflowUiAction: vi.fn(),
  layoutProps: {
    headerProps: {},
    branchNavigatorProps: {},
    messageListProps: {},
    composerProps: {},
    sidebarProps: {},
    floatingElements: null,
  },
};

const mockFacadeState: {
  meta: { historyData: { session: { title: string } } | null };
  session: { tempChatTitle: string | null };
  t: (key: string) => string;
} = {
  meta: {
    historyData: null,
  },
  session: {
    tempChatTitle: null,
  },
  t: (key: string) => key,
};

vi.mock("@/features/chat/facade", () => ({
  CHAT_SESSION_PRESENTATION_STATUS: { ready: "ready", loading: "loading", error: "error" },
  useChatPageFacade: () => {
    const pageTitle = (() => {
      if (mockStateValues.isLoadingHistory) {
        return "FiloMesa";
      }
      if (mockFacadeState.meta.historyData?.session?.title) {
        return mockFacadeState.meta.historyData.session.title;
      }
      if (mockFacadeState.session.tempChatTitle) {
        return mockFacadeState.session.tempChatTitle;
      }
      return mockFacadeState.t("chat.actions.newChat");
    })();
    return { ...mockStateValues, pageTitle };
  },
}));

vi.mock("@/features/chat/components/pageSections/ChatLayoutSection", () => ({
  ChatLayoutSection: () => <div>Chat Layout</div>,
}));

describe("ChatPage Title", () => {
  let originalTitle: string;

  beforeEach(() => {
    originalTitle = document.title;
    mockFacadeState.meta.historyData = null;
    mockFacadeState.session.tempChatTitle = null;
    mockStateValues.isLoadingHistory = false;
  });

  afterEach(() => {
    document.title = originalTitle;
    vi.clearAllMocks();
  });

  it("should set title to 'New Chat' when no session or temp title", async () => {
    mockFacadeState.meta.historyData = null;
    mockFacadeState.session.tempChatTitle = null;

    render(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("chat.actions.newChat");
    });
  });

  it("should set title to session title when session exists", async () => {
    mockFacadeState.meta.historyData = {
      session: { title: "My Chat Session" },
    };
    mockFacadeState.session.tempChatTitle = null;

    render(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("My Chat Session");
    });
  });

  it("should set title to temp chat title when no session but temp title exists", async () => {
    mockFacadeState.meta.historyData = null;
    mockFacadeState.session.tempChatTitle = "Temporary Chat Title";

    render(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("Temporary Chat Title");
    });
  });

  it("should prioritize session title over temp title", async () => {
    mockFacadeState.meta.historyData = {
      session: { title: "Saved Session" },
    };
    mockFacadeState.session.tempChatTitle = "Temporary Title";

    render(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("Saved Session");
    });
  });

  it("should update title when session title changes", async () => {
    mockFacadeState.meta.historyData = {
      session: { title: "Initial Title" },
    };

    const { rerender } = render(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("Initial Title");
    });

    // Simulate title change
    mockFacadeState.meta.historyData = {
      session: { title: "Updated Title" },
    };

    rerender(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("Updated Title");
    });
  });

  it("should update title when temp title changes", async () => {
    mockFacadeState.meta.historyData = null;
    mockFacadeState.session.tempChatTitle = "First Temp Title";

    const { rerender } = render(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("First Temp Title");
    });

    // Simulate temp title change
    mockFacadeState.session.tempChatTitle = "Second Temp Title";

    rerender(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("Second Temp Title");
    });
  });

  it("should handle transition from temp title to session title", async () => {
    mockFacadeState.meta.historyData = null;
    mockFacadeState.session.tempChatTitle = "Temporary Title";

    const { rerender } = render(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("Temporary Title");
    });

    // Simulate saving the chat (temp becomes session)
    mockFacadeState.meta.historyData = {
      session: { title: "Saved Title" },
    };
    mockFacadeState.session.tempChatTitle = null;

    rerender(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("Saved Title");
    });
  });

  it("should keep the last title on unmount to avoid a flash during page transitions", async () => {
    mockFacadeState.meta.historyData = {
      session: { title: "Test Session" },
    };

    const { unmount } = render(<ChatPage />);

    await waitFor(() => {
      expect(document.title).toBe("Test Session");
    });

    unmount();
    expect(document.title).toBe("Test Session");
  });

  it("should show default title during loading", () => {
    mockStateValues.isLoadingHistory = true;
    mockFacadeState.meta.historyData = null;
    mockFacadeState.session.tempChatTitle = null;

    render(<ChatPage />);

    // Title shows "FiloMesa" while loading
    expect(document.title).toBe("FiloMesa");
  });
});
