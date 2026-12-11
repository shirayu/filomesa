import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { NotificationProvider } from "@/features/notifications/NotificationProvider";
import type { SonnerAdapter } from "@/features/notifications/sonnerAdapter";
import { render, screen, waitFor } from "@/test/utils/test-utils";
import { ChatHistoryPage } from "../../chat/history";

vi.mock("react-i18next", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-i18next")>();
  return {
    ...actual,
    useTranslation: () => ({
      t: (key: string, options?: { count?: number }) =>
        key === "chat.sessions.exportSuccessWithSkippedMedia" && options?.count !== undefined
          ? `${key}:${options.count}`
          : key,
    }),
  };
});

vi.mock("@/hooks/usePageTitle", () => ({ usePageTitle: vi.fn() }));
vi.mock("@/hooks/useTempChatNavigationGuard", () => ({
  useTempChatNavigationGuard: () => ({ confirmNavigation: (fn: () => void) => fn() }),
}));
vi.mock("@/lib/datetime", () => ({ useDateTime: () => ({ formatDisplay: (value: string) => value }) }));
vi.mock("@/hooks/useGlobalSearch", () => ({ useGlobalSearch: () => ({ openSearch: vi.fn() }) }));
vi.mock("@/features/chat/sessions/DeleteSessionDialog", () => ({ DeleteSessionDialog: () => null }));

const mockDeleteSessionsDialogProps = vi.fn();
vi.mock("@/features/chat/sessions/DeleteSessionsDialog", () => ({
  DeleteSessionsDialog: (props: { open: boolean; sessionIds: string[] }) => {
    mockDeleteSessionsDialogProps(props);
    return props.open ? <div data-testid="delete-sessions-dialog">{props.sessionIds.join(",")}</div> : null;
  },
}));

const { mockDownloadBlob, mockExportChatSessionsZip, mockExportPersistedChatSession } = vi.hoisted(() => ({
  mockDownloadBlob: vi.fn(),
  mockExportChatSessionsZip: vi.fn(),
  mockExportPersistedChatSession: vi.fn(),
}));
vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: { exportChatSessionsZip: (...args: unknown[]) => mockExportChatSessionsZip(...args) },
}));
vi.mock("@/features/chat/import-export/useChatExport", () => ({
  useChatExport: () => ({ exportPersistedChatSession: mockExportPersistedChatSession }),
}));
vi.mock("@/lib/downloadFile", () => ({ downloadBlob: (...args: unknown[]) => mockDownloadBlob(...args) }));

const mockUseChatSessions = vi.fn();
vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  usePagedChatSessionList: (...args: unknown[]) => mockUseChatSessions(...args),
}));

const mockNavigate = vi.fn();
vi.mock("react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-router")>();
  return { ...actual, useNavigate: () => mockNavigate };
});

const emptySessions = { sessions: [], isLoading: false, isFetching: false, error: null, totalCount: 0 };

const sessions = [
  { id: "s1", title: "Session One", created_at: "2024-01-01T00:00:00Z", last_activity: null, metadata: null },
  { id: "s2", title: "Session Two", created_at: "2024-01-02T00:00:00Z", last_activity: null, metadata: null },
];

const renderHistoryWithNotificationAdapter = (): SonnerAdapter => {
  const adapter: SonnerAdapter = { show: vi.fn() };
  render(
    <NotificationProvider adapter={adapter}>
      <ChatHistoryPage />
    </NotificationProvider>,
  );
  return adapter;
};

const expectExportNotification = (adapter: SonnerAdapter, level: "success" | "error", message: string) => {
  expect(adapter.show).toHaveBeenLastCalledWith(
    expect.objectContaining({ kind: "user-message", level, source: "chat", message }),
    expect.anything(),
  );
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
};

describe("ChatHistoryPage bulk selection", () => {
  beforeEach(() => {
    mockUseChatSessions.mockReset();
    mockNavigate.mockClear();
    mockDeleteSessionsDialogProps.mockClear();
    mockExportChatSessionsZip.mockReset();
    mockExportPersistedChatSession.mockReset();
    mockDownloadBlob.mockReset();
    vi.useRealTimers();
  });

  it("selects multiple sessions and opens the bulk delete confirmation", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions });
    render(<ChatHistoryPage />);

    const sessionCheckboxes = screen.getAllByRole("checkbox", { name: "chat.sessions.bulk.selectSession" });
    await user.click(sessionCheckboxes[0]);
    await user.click(sessionCheckboxes[1]);
    expect(screen.getByRole("button", { name: "chat.sessions.bulk.delete" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "chat.sessions.bulk.delete" }));

    expect(screen.getByTestId("delete-sessions-dialog")).toHaveTextContent("s1,s2");
    expect(mockDeleteSessionsDialogProps).toHaveBeenLastCalledWith(
      expect.objectContaining({ open: true, sessionIds: ["s1", "s2"] }),
    );
  });

  it("keeps card navigation independent from checkbox selection", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions: [sessions[0]] });
    render(<ChatHistoryPage />);

    await user.click(screen.getByTestId("history-session-link"));

    expect(mockNavigate).toHaveBeenCalledWith(expect.stringContaining("s1"));
    expect(screen.getByRole("checkbox", { name: "chat.sessions.bulk.selectSession" })).not.toBeChecked();
  });

  it("selects all visible sessions with the select-all checkbox", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions });
    render(<ChatHistoryPage />);

    await user.click(screen.getByRole("checkbox", { name: "chat.sessions.bulk.selectAll" }));

    const sessionCheckboxes = screen.getAllByRole("checkbox", { name: "chat.sessions.bulk.selectSession" });
    expect(sessionCheckboxes[0]).toBeChecked();
    expect(sessionCheckboxes[1]).toBeChecked();
  });

  it("removes sessions from selection when refreshed data no longer contains them", async () => {
    const user = userEvent.setup();
    mockExportChatSessionsZip.mockResolvedValue({ blob: new Blob(["zip"]), skippedMediaCount: 0 });
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions });
    const { rerender } = render(<ChatHistoryPage />);

    await user.click(screen.getAllByRole("checkbox", { name: "chat.sessions.bulk.selectSession" })[0]);

    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions: [sessions[1]] });
    rerender(<ChatHistoryPage />);

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "chat.sessions.bulk.export" })).not.toBeInTheDocument();
    });

    await user.click(screen.getByRole("checkbox", { name: "chat.sessions.bulk.selectSession" }));
    await user.click(screen.getByRole("button", { name: "chat.sessions.bulk.export" }));

    expect(mockExportChatSessionsZip).toHaveBeenCalledWith(["s2"], "json");
  });

  it("downloads selected sessions as one ZIP", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2025-01-01T00:00:00.987Z"));
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions });
    const zipBlob = new Blob(["zip"]);
    mockExportChatSessionsZip.mockResolvedValue({ blob: zipBlob, skippedMediaCount: 2 });
    const adapter = renderHistoryWithNotificationAdapter();

    await user.click(screen.getAllByRole("checkbox", { name: "chat.sessions.bulk.selectSession" })[0]);
    await user.click(screen.getByRole("button", { name: "chat.sessions.bulk.export" }));

    expect(mockExportChatSessionsZip).toHaveBeenCalledWith(["s1"], "json");
    expect(mockDownloadBlob).toHaveBeenCalledWith(zipBlob, "chat-export-2025-01-01T00-00-00.zip", "application/zip");
    expectExportNotification(adapter, "success", "chat.sessions.exportSuccessWithSkippedMedia:2");
  });

  it("downloads one session without navigating and reports skipped media", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions: [sessions[0]] });
    mockExportPersistedChatSession.mockResolvedValue(3);
    const adapter = renderHistoryWithNotificationAdapter();

    await user.click(screen.getByRole("button", { name: "chat.sessions.download" }));

    expect(mockNavigate).not.toHaveBeenCalled();
    expect(mockExportPersistedChatSession).toHaveBeenCalledWith("s1");
    await waitFor(() => expectExportNotification(adapter, "success", "chat.sessions.exportSuccessWithSkippedMedia:3"));
  });

  it("disables bulk and duplicate row downloads while a single export is running", async () => {
    const user = userEvent.setup();
    let resolveExport: ((skippedMediaCount: number) => void) | undefined;
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions: [sessions[0]] });
    mockExportPersistedChatSession.mockReturnValue(
      new Promise<number>((resolve) => {
        resolveExport = resolve;
      }),
    );
    const adapter = renderHistoryWithNotificationAdapter();

    await user.click(screen.getByRole("checkbox", { name: "chat.sessions.bulk.selectSession" }));
    const downloadButton = screen.getByRole("button", { name: "chat.sessions.download" });
    await user.click(downloadButton);

    await waitFor(() => {
      expect(downloadButton).toBeDisabled();
      expect(screen.getByRole("button", { name: "chat.sessions.bulk.exporting" })).toBeDisabled();
    });
    resolveExport?.(0);
    await waitFor(() => expectExportNotification(adapter, "success", "chat.sessions.exportSuccess"));
  });

  it("keeps selection after a bulk field-invalid error so it can be reduced and retried", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions });
    mockExportChatSessionsZip.mockRejectedValue({
      detail: "too many sessions",
      error_id: "00000000-0000-4000-8000-000000000001",
      error_code: "error.validation.fieldInvalid",
      category: "validation",
      workflow_error_policy: null,
      timestamp: "2024-01-01T00:00:00Z",
    });
    const adapter = renderHistoryWithNotificationAdapter();

    await user.click(screen.getAllByRole("checkbox", { name: "chat.sessions.bulk.selectSession" })[0]);
    await user.click(screen.getByRole("button", { name: "chat.sessions.bulk.export" }));

    await waitFor(() => expectExportNotification(adapter, "error", "chat.sessions.bulk.exportLimitError"));
    expect(screen.getByText("chat.sessions.bulk.selectedCount")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "chat.sessions.bulk.export" })).toBeEnabled();
  });

  it("reports a generic error when the ZIP export fails", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions });
    mockExportChatSessionsZip.mockRejectedValue(new Error("unexpected export failure"));
    const adapter = renderHistoryWithNotificationAdapter();

    await user.click(screen.getAllByRole("checkbox", { name: "chat.sessions.bulk.selectSession" })[0]);
    await user.click(screen.getByRole("button", { name: "chat.sessions.bulk.export" }));

    await waitFor(() => expectExportNotification(adapter, "error", "chat.sessions.exportError"));
  });

  it("reports a generic error when a single session export fails", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue({ ...emptySessions, sessions: [sessions[0]] });
    mockExportPersistedChatSession.mockRejectedValue(new Error("unexpected export failure"));
    const adapter = renderHistoryWithNotificationAdapter();

    await user.click(screen.getByRole("button", { name: "chat.sessions.download" }));

    await waitFor(() => expectExportNotification(adapter, "error", "chat.sessions.exportError"));
  });
});
