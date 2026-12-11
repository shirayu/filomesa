import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render as baseRender, fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "@/lib/i18n";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { CrossSessionSearchChatMessageResult } from "@/types/api/types.gen";
import type { MessageId } from "@/types/semantic-types.gen";
import { ChatSearchTab } from "./ChatSearchTab";

const mockUseGlobalChatSearch = vi.fn();
const mockTriggerChatHistoryReconciliation = vi.fn().mockResolvedValue(undefined);
const mockConfirmNavigation = vi.fn<(action: () => void) => void>();
const mockNavigate = vi.fn();

vi.mock("./useGlobalChatSearch", () => ({
  useGlobalChatSearch: (query: string) => mockUseGlobalChatSearch(query),
}));

vi.mock("virtua", () => ({
  VList: ({
    children,
    data,
    ...props
  }: {
    children?: (item: unknown, index: number) => ReactNode;
    data?: unknown[];
  }) => <div {...props}>{typeof children === "function" ? data?.map(children) : children}</div>,
}));

vi.mock("./globalChatSearchPort", () => ({
  useGlobalChatSearchPort: () => ({
    reconcileSession: (...args: unknown[]) => mockTriggerChatHistoryReconciliation(...args),
  }),
}));

vi.mock("@/hooks/useTempChatNavigationGuard", () => ({
  useTempChatNavigationGuard: () => ({ confirmNavigation: mockConfirmNavigation }),
}));

vi.mock("react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-router")>();
  return { ...actual, useNavigate: () => mockNavigate };
});

const result: CrossSessionSearchChatMessageResult = {
  message: {
    id: buildMessageId("message-1"),
    role: "user",
    parts: [{ type: "text", text: "hello world" }],
    session_id: buildSessionId("session-1"),
    user_id: buildUserId("user-1"),
    parent_chat_message_id: null,
    created_at: "2025-01-01T00:00:00.000Z",
  },
  snippet: "hello world",
  session_id: buildSessionId("session-1"),
  session_title: "My Session",
};

const renderTab = (query: string, onNavigateToResult = vi.fn()) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const utils = baseRender(
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <ChatSearchTab query={query} onNavigateToResult={onNavigateToResult} />
        </MemoryRouter>
      </QueryClientProvider>
    </I18nextProvider>,
  );
  return { ...utils, onNavigateToResult };
};

describe("ChatSearchTab", () => {
  beforeEach(() => {
    mockUseGlobalChatSearch.mockReset();
    mockTriggerChatHistoryReconciliation.mockClear();
    mockConfirmNavigation.mockReset();
    mockConfirmNavigation.mockImplementation((action) => action());
    mockNavigate.mockReset();
  });

  it("normal click triggers reconciliation, navigation, and modal close after guard confirmation", async () => {
    const user = userEvent.setup();
    mockUseGlobalChatSearch.mockReturnValue({
      results: [result],
      totalCount: 1,
      isSearching: false,
      hasMore: false,
      loadMore: vi.fn(),
      renderSnippet: (text: string) => text,
      renderHighlight: (text: string) => text,
    });
    const { onNavigateToResult } = renderTab("hello");

    await user.click(screen.getByText("hello world"));

    expect(mockConfirmNavigation).toHaveBeenCalledWith(expect.any(Function));
    expect(mockTriggerChatHistoryReconciliation).toHaveBeenCalledWith(expect.any(Object), buildSessionId("session-1"));
    expect(mockNavigate).toHaveBeenCalledWith(
      `/chat/${buildSessionId("session-1")}?messageId=${buildMessageId("message-1")}`,
    );
    expect(onNavigateToResult).toHaveBeenCalled();
  });

  it("uses VList as the result scroll owner and keeps load more outside row rendering", () => {
    const loadMore = vi.fn();
    mockUseGlobalChatSearch.mockReturnValue({
      results: [result],
      totalCount: 2,
      isSearching: false,
      hasMore: true,
      loadMore,
      resultListResetVersion: 0,
      renderSnippet: (text: string) => text,
      renderHighlight: (text: string) => text,
    });

    renderTab("hello");

    const scrollOwner = screen.getByTestId("global-search-chat-scroll-owner");
    expect(scrollOwner).toHaveAttribute("data-scroll-owner", "global-search-chat");
    expect(screen.getAllByTestId("global-search-chat-result-row")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(loadMore).toHaveBeenCalledOnce();
  });

  it("navigates to the session without a messageId param when the result has no message id", async () => {
    const user = userEvent.setup();
    const resultWithoutMessageId: CrossSessionSearchChatMessageResult = {
      ...result,
      message: { ...result.message, id: createInvalidPayload<MessageId>(null) },
    };
    mockUseGlobalChatSearch.mockReturnValue({
      results: [resultWithoutMessageId],
      totalCount: 1,
      isSearching: false,
      hasMore: false,
      loadMore: vi.fn(),
      renderSnippet: (text: string) => text,
      renderHighlight: (text: string) => text,
    });
    renderTab("hello");

    await user.click(screen.getByText("hello world"));

    expect(mockNavigate).toHaveBeenCalledWith(`/chat/${buildSessionId("session-1")}`);
  });

  it("does not navigate, reconcile, or close before the leave guard confirms", async () => {
    const user = userEvent.setup();
    mockConfirmNavigation.mockImplementation(() => undefined);
    mockUseGlobalChatSearch.mockReturnValue({
      results: [result],
      totalCount: 1,
      isSearching: false,
      hasMore: false,
      loadMore: vi.fn(),
      renderSnippet: (text: string) => text,
      renderHighlight: (text: string) => text,
    });
    const { onNavigateToResult } = renderTab("hello");

    await user.click(screen.getByText("hello world"));

    expect(mockConfirmNavigation).toHaveBeenCalled();
    expect(mockTriggerChatHistoryReconciliation).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalled();
    expect(onNavigateToResult).not.toHaveBeenCalled();
  });

  it("renders a real anchor href so modifier-click / new-tab Link semantics work natively", () => {
    mockUseGlobalChatSearch.mockReturnValue({
      results: [result],
      totalCount: 1,
      isSearching: false,
      hasMore: false,
      loadMore: vi.fn(),
      renderSnippet: (text: string) => text,
      renderHighlight: (text: string) => text,
    });
    renderTab("hello");

    const link = screen.getByText("hello world").closest("a");
    expect(link).not.toBeNull();
    expect(link?.getAttribute("href")).toBe(
      `/chat/${buildSessionId("session-1")}?messageId=${buildMessageId("message-1")}`,
    );
  });

  it("shows a placeholder and does not render results for an empty query", () => {
    mockUseGlobalChatSearch.mockReturnValue({
      results: [],
      totalCount: 0,
      isSearching: false,
      hasMore: false,
      loadMore: vi.fn(),
      renderSnippet: (text: string) => text,
      renderHighlight: (text: string) => text,
    });
    renderTab("");

    expect(screen.queryByTestId("global-search-chat-results")).not.toBeInTheDocument();
  });
});
