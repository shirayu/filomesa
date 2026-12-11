import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { I18nextProvider } from "react-i18next";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationProvider } from "@/features/notifications/NotificationProvider";
import { QueryErrorNotificationProvider } from "@/features/notifications/QueryErrorNotificationProvider";
import i18n from "@/lib/i18n";
import { useInfiniteChatSessionList, usePagedChatSessionList } from "./chatSessionListQueries";
import { chatSessionService } from "./chatSessionService";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

vi.mock("./chatSessionService", () => ({
  chatSessionService: {
    listSessions: vi.fn(),
  },
}));

const InfiniteListProbe = () => {
  const query = useInfiniteChatSessionList();
  return <div data-testid="status">{query.status}</div>;
};

const PagedListProbe = () => {
  const query = usePagedChatSessionList();
  return <div data-testid="status">{query.status}</div>;
};

const renderWithProviders = (children: React.ReactNode) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <NotificationProvider>
          <QueryErrorNotificationProvider>{children}</QueryErrorNotificationProvider>
        </NotificationProvider>
      </QueryClientProvider>
    </I18nextProvider>,
  );
};

describe("chat session list reporter integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows the safe empty-response reason as the toast body when the infinite session list fetch returns no data", async () => {
    vi.mocked(chatSessionService.listSessions).mockResolvedValue(undefined);
    renderWithProviders(<InfiniteListProbe />);

    await screen.findByText("error", {}, { timeout: 3000 });

    expect(toast.error).toHaveBeenCalledWith(i18n.t("error.client.chatSessions.listEmptyResponse"), expect.anything());
    expect(toast.error).not.toHaveBeenCalledWith(i18n.t("chat.sessions.loadError"), expect.anything());
  });

  it("shows the safe empty-response reason as the toast body when the paged session list fetch returns no data", async () => {
    vi.mocked(chatSessionService.listSessions).mockResolvedValue(undefined);
    renderWithProviders(<PagedListProbe />);

    await screen.findByText("error", {}, { timeout: 3000 });

    expect(toast.error).toHaveBeenCalledWith(i18n.t("error.client.chatSessions.listEmptyResponse"), expect.anything());
  });

  it("falls back to the fixed load-error message for an unrecognized session list failure", async () => {
    vi.mocked(chatSessionService.listSessions).mockRejectedValue(new Error("network exploded"));
    renderWithProviders(<InfiniteListProbe />);

    await screen.findByText("error", {}, { timeout: 3000 });

    expect(toast.error).toHaveBeenCalledWith(i18n.t("chat.sessions.loadError"), expect.anything());
  });
});
