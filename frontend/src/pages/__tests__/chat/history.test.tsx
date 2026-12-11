import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render as baseRender } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@/test/utils/test-utils";
import { ChatHistoryPage } from "../../chat/history";

vi.mock("react-i18next", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-i18next")>();
  return {
    ...actual,
    useTranslation: () => ({ t: (key: string) => key }),
  };
});

vi.mock("@/hooks/usePageTitle", () => ({ usePageTitle: vi.fn() }));

vi.mock("@/hooks/useTempChatNavigationGuard", () => ({
  useTempChatNavigationGuard: () => ({ confirmNavigation: (fn: () => void) => fn() }),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({ formatDisplay: (v: string) => v }),
}));

const mockOpenSearch = vi.fn();
vi.mock("@/hooks/useGlobalSearch", () => ({
  useGlobalSearch: () => ({ openSearch: mockOpenSearch }),
}));

const mockDeleteDialogProps = vi.fn();
vi.mock("@/features/chat/sessions/DeleteSessionDialog", () => ({
  DeleteSessionDialog: (props: { open: boolean; sessionId: string | null }) => {
    mockDeleteDialogProps(props);
    return props.open ? <div data-testid="delete-session-dialog">{props.sessionId}</div> : null;
  },
}));

vi.mock("@/features/chat/sessions/DeleteSessionsDialog", () => ({
  DeleteSessionsDialog: () => null,
}));

vi.mock("@/features/chat/import-export/useChatExport", () => ({
  useChatExport: () => ({ exportPersistedChatSession: vi.fn() }),
}));

const mockUseChatSessions = vi.fn();
vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  usePagedChatSessionList: (...args: unknown[]) => mockUseChatSessions(...args),
}));

const mockTriggerChatHistoryReconciliation = vi.fn().mockResolvedValue(undefined);
vi.mock("@/features/chat/sessions/chatHistoryReconciliationTrigger", () => ({
  triggerChatHistoryReconciliation: (...args: unknown[]) => mockTriggerChatHistoryReconciliation(...args),
}));

const mockNavigate = vi.fn();
vi.mock("react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-router")>();
  return { ...actual, useNavigate: () => mockNavigate };
});

const emptySessions = {
  sessions: [],
  isLoading: false,
  isFetching: false,
  error: null,
  totalCount: 0,
};

const renderWithHistoryUrl = (entry: string) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return baseRender(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[entry]}>
        <ChatHistoryPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe("ChatHistoryPage", () => {
  beforeEach(() => {
    mockUseChatSessions.mockReset();
    mockTriggerChatHistoryReconciliation.mockClear();
    mockNavigate.mockClear();
    mockDeleteDialogProps.mockClear();
    mockOpenSearch.mockClear();
  });

  it("shows loading state", () => {
    mockUseChatSessions.mockReturnValue({ ...emptySessions, isLoading: true });
    render(<ChatHistoryPage />);
    expect(screen.getByText("chat.sessions.loading")).toBeInTheDocument();
  });

  it("shows error state", () => {
    mockUseChatSessions.mockReturnValue({ ...emptySessions, error: new Error("fail") });
    render(<ChatHistoryPage />);
    expect(screen.getByText("chat.sessions.loadError")).toBeInTheDocument();
  });

  it("shows empty state when no sessions", () => {
    mockUseChatSessions.mockReturnValue(emptySessions);
    render(<ChatHistoryPage />);
    expect(screen.getByText("chat.sessions.noSessions")).toBeInTheDocument();
  });

  it("omits New Chat from the history header actions", () => {
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [
        { id: "s1", title: "Session One", created_at: "2024-01-01T00:00:00Z", last_activity: null, metadata: null },
      ],
    });
    render(<ChatHistoryPage />);

    expect(screen.getByRole("link", { name: "navigation.myMedia" })).toHaveClass("border");
    expect(screen.getByRole("button", { name: "chat.sessions.searchMessages" })).toHaveClass("border");
    expect(screen.queryByRole("link", { name: "chat.actions.newChat" })).not.toBeInTheDocument();
  });

  it("renders session list", () => {
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [
        {
          id: "s1",
          title: "Session One",
          created_at: "2024-01-01T00:00:00Z",
          last_activity: "2024-01-02T00:00:00Z",
          metadata: { message_count: 5, models_used: ["gpt-4"] },
        },
      ],
    });
    render(<ChatHistoryPage />);
    expect(screen.getByText("Session One")).toBeInTheDocument();
  });

  it("navigates to session on click", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [
        { id: "s1", title: "Session One", created_at: "2024-01-01T00:00:00Z", last_activity: null, metadata: null },
      ],
    });
    render(<ChatHistoryPage />);
    await user.click(screen.getByTestId("history-session-link"));
    expect(mockNavigate).toHaveBeenCalledWith(expect.stringContaining("s1"));
  });

  it("shows download and delete buttons beside the row link", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [
        {
          id: "s1",
          title: "Session One",
          preview: "A recent message",
          created_at: "2024-01-01T00:00:00Z",
          last_activity: "2024-01-02T00:00:00Z",
          metadata: { message_count: 7, models_used: ["gpt-4"] },
        },
      ],
    });
    render(<ChatHistoryPage />);
    const row = screen.getByTestId("history-session-row");
    expect(within(row).getByTestId("history-session-link")).toBeInTheDocument();
    expect(within(row).getByRole("button", { name: "chat.sessions.download" })).toBeInTheDocument();
    expect(within(row).getAllByRole("button")).toHaveLength(2);

    await user.click(within(row).getByTestId("chat-session-delete-button"));

    expect(mockNavigate).not.toHaveBeenCalled();
    expect(screen.getByTestId("delete-session-dialog")).toHaveTextContent("s1");
  });

  it("shows page information and navigation when multiple pages exist", () => {
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [{ id: "s1", title: "S1", created_at: "2024-01-01T00:00:00Z", last_activity: null, metadata: null }],
      totalCount: 25,
    });
    render(<ChatHistoryPage />);
    expect(screen.getByTestId("history-pagination")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "chat.sessions.pagination.previous" })).toHaveLength(2);
    expect(screen.getAllByRole("button", { name: "chat.sessions.pagination.next" })).toHaveLength(2);
    for (const button of screen.getAllByRole("button", { name: "chat.sessions.pagination.previous" })) {
      expect(button).toBeDisabled();
    }
    for (const button of screen.getAllByRole("button", { name: "chat.sessions.pagination.next" })) {
      expect(button).not.toBeDisabled();
    }
  });

  it("changes the URL and requests the next page from either pager", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [{ id: "s1", title: "S1", created_at: "2024-01-01T00:00:00Z", last_activity: null, metadata: null }],
      totalCount: 25,
    });
    render(<ChatHistoryPage />);
    await user.click(screen.getAllByRole("button", { name: "chat.sessions.pagination.next" })[0]);
    await waitFor(() => expect(mockUseChatSessions).toHaveBeenLastCalledWith(expect.objectContaining({ page: 1 })));
    await user.click(screen.getAllByRole("button", { name: "chat.sessions.pagination.next" })[1]);
    await waitFor(() => expect(mockUseChatSessions).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 })));
  });

  it("search button is enabled even when there are no sessions", () => {
    mockUseChatSessions.mockReturnValue(emptySessions);
    render(<ChatHistoryPage />);
    const searchBtn = screen.getByText("chat.sessions.searchMessages");
    expect(searchBtn.closest("button")).not.toBeDisabled();
  });

  it("opens the global search modal on the chat tab when search button clicked", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [{ id: "s1", title: "S1", created_at: "2024-01-01T00:00:00Z", last_activity: null, metadata: null }],
    });
    render(<ChatHistoryPage />);
    await user.click(screen.getByRole("button", { name: "chat.sessions.searchMessages" }));
    expect(mockOpenSearch).toHaveBeenCalledWith("chat");
  });

  it("keeps the current rows and shows fetching state while changing pages", () => {
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [{ id: "s1", title: "S1", created_at: "2024-01-01T00:00:00Z", last_activity: null, metadata: null }],
      totalCount: 25,
      isFetching: true,
    });
    render(<ChatHistoryPage />);
    expect(screen.getByText("chat.sessions.loading")).toBeInTheDocument();
    expect(screen.getByText("S1")).toBeInTheDocument();
    for (const button of screen.getAllByRole("button")) {
      if (button.closest('[data-testid="pagination-controls"]')) expect(button).toBeDisabled();
    }
  });

  it("disables next on the last page", () => {
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [{ id: "s1", title: "S1", created_at: "2024-01-01T00:00:00Z", last_activity: null, metadata: null }],
      totalCount: 10,
    });
    render(<ChatHistoryPage />);
    for (const button of screen.getAllByRole("button", { name: "chat.sessions.pagination.next" })) {
      expect(button).toBeDisabled();
    }
  });

  it("navigates to new chat from empty state button", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue(emptySessions);
    render(<ChatHistoryPage />);
    const emptyStateBtn = screen.getAllByText("chat.actions.newChat").at(-1)!;
    await user.click(emptyStateBtn);
    expect(mockNavigate).toHaveBeenCalled();
  });

  it("keyboard Enter on session row triggers navigation", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [
        { id: "s2", title: "Session Two", created_at: "2024-02-01T00:00:00Z", last_activity: null, metadata: null },
      ],
    });
    render(<ChatHistoryPage />);
    const row = screen.getByTestId("history-session-link");
    row.focus();
    await user.keyboard("{Enter}");
    expect(mockNavigate).toHaveBeenCalledWith(expect.stringContaining("s2"));
  });

  it("passes the default sort and changes sort from the pager", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [
        { id: "s3", title: "Project Orion", created_at: "2024-03-01T00:00:00Z", last_activity: null, metadata: null },
      ],
      totalCount: 21,
      lastPage: { total_count: 1 },
    });

    render(<ChatHistoryPage />);

    expect(mockUseChatSessions).toHaveBeenCalledWith(
      expect.objectContaining({ page: 0, limit: 10, sort: "last_activity_desc" }),
    );

    await user.click(screen.getAllByRole("combobox", { name: "chat.sessions.sortLabel" })[0]);
    await user.click(screen.getByRole("option", { name: "chat.sessions.sort.title_asc" }));
    await waitFor(() => {
      expect(mockUseChatSessions).toHaveBeenLastCalledWith(expect.objectContaining({ page: 0, sort: "title_asc" }));
    });
  });

  it("restores page and sort from the URL while ignoring removed filters", () => {
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [
        { id: "s2", title: "Project Orion", created_at: "2024-03-01T00:00:00Z", last_activity: null, metadata: null },
      ],
      totalCount: 21,
    });

    renderWithHistoryUrl("/chat/history?page=2&title=project&model=openai%2Fgpt-4&sort=title_asc");

    expect(mockUseChatSessions).toHaveBeenCalledWith(
      expect.objectContaining({
        page: 1,
        limit: 10,
        sort: "title_asc",
      }),
    );
    expect(screen.getAllByLabelText("chat.sessions.sortLabel")).toHaveLength(2);
    expect(screen.getAllByLabelText("chat.sessions.pageSizeLabel")).toHaveLength(2);
  });

  it("changes the page size and resets to the first page", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [{ id: "s4", title: "Session Four", created_at: "2024-04-01T00:00:00Z", last_activity: null }],
      totalCount: 51,
    });

    renderWithHistoryUrl("/chat/history?page=3");

    await user.click(screen.getAllByRole("combobox", { name: "chat.sessions.pageSizeLabel" })[0]);
    await user.click(screen.getAllByRole("option", { name: "chat.sessions.pageSizeOption" })[1]);

    await waitFor(() => {
      expect(mockUseChatSessions).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 0, limit: 20, sort: "last_activity_desc" }),
      );
    });
  });

  it("normalizes an out-of-range page when the history is empty", async () => {
    mockUseChatSessions.mockReturnValue(emptySessions);

    renderWithHistoryUrl("/chat/history?page=3");

    await waitFor(() => {
      expect(mockUseChatSessions).toHaveBeenLastCalledWith(expect.objectContaining({ page: 0 }));
    });
  });

  it("waits for the requested page before normalizing its URL", () => {
    mockUseChatSessions.mockReturnValue({ ...emptySessions, isLoading: true });

    renderWithHistoryUrl("/chat/history?page=3");

    expect(mockUseChatSessions).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 }));
  });

  it("normalizes an out-of-range page after the last session is removed", async () => {
    mockUseChatSessions.mockReturnValue({
      ...emptySessions,
      sessions: [{ id: "s-last", title: "Last Session", created_at: "2024-01-01T00:00:00Z", last_activity: null }],
      totalCount: 10,
    });

    renderWithHistoryUrl("/chat/history?page=2");

    await waitFor(() => {
      expect(mockUseChatSessions).toHaveBeenLastCalledWith(expect.objectContaining({ page: 0 }));
    });
  });
});
