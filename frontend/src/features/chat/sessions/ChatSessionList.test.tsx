import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { render, screen, within } from "@/test/utils/test-utils";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { ChatSessionList } from "./ChatSessionList";
import { SESSION_MUTATION_AVAILABILITY, type SessionMutationAvailability } from "./chatSaveCoordinator";

type UseChatSessionsResult = {
  sessions: ChatSessionResponse[];
  isLoading: boolean;
  fetchNextPage: () => unknown;
  hasNextPage?: boolean;
  isFetchingNextPage: boolean;
};

type UseChatSessionsHook = (options?: { limit?: number }) => UseChatSessionsResult;

const mockUseChatSessions = vi.fn<UseChatSessionsHook>();
const mockUseUserSetting = vi.fn(() => ({
  setting: {
    settings: { chat: { session_display: { show_session_message_count: false, show_session_preview: false } } },
  },
}));
const mockFormatDisplay = vi.fn((value: string) => `formatted-${value}`);
const mockNavigate = vi.fn();
const mockConfirmNavigation = vi.fn<(action: () => void) => void>();
let mockLocationPathname = "/chat";
let mockLocationHash = "";
const mockDeleteDialogProps = vi.fn();
const mockSidebarTitleEditorProps = vi.fn();
const mockAvailabilitySessionId = vi.fn();
const mockDepartureCommand = vi.fn();
let mockMutationAvailability: SessionMutationAvailability = SESSION_MUTATION_AVAILABILITY.AVAILABLE;

vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  useInfiniteChatSessionList: (options?: { limit?: number }) => mockUseChatSessions(options),
}));

vi.mock("virtua", async () => import("@/test/mocks/virtua"));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    formatDisplay: mockFormatDisplay,
  }),
}));

vi.mock("@/hooks/useTempChatNavigationGuard", () => ({
  useTempChatNavigationGuard: () => ({
    confirmNavigation: mockConfirmNavigation,
  }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => mockUseUserSetting(),
}));

vi.mock("./useSessionMutationAvailability", () => ({
  useSessionMutationAvailability: (sessionId?: string) => {
    mockAvailabilitySessionId(sessionId);
    return mockMutationAvailability;
  },
}));

vi.mock("./SidebarTitleEditor", () => ({
  SidebarTitleEditor: (props: {
    sessionId: string;
    onFinish: () => void;
    persistedMutationUnavailableReason?: string;
  }) => {
    mockSidebarTitleEditorProps(props);
    return (
      <div data-testid={`sidebar-title-editor-${props.sessionId}`}>
        <button
          type="button"
          data-testid={`sidebar-title-save-${props.sessionId}`}
          disabled={Boolean(props.persistedMutationUnavailableReason)}
        >
          Save
        </button>
        <button type="button" data-testid={`finish-edit-${props.sessionId}`} onClick={props.onFinish}>
          Finish Editing
        </button>
      </div>
    );
  },
}));

vi.mock("./DeleteSessionDialog", () => ({
  DeleteSessionDialog: (props: {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    sessionId: string | null;
    departureCommand?: (sessionId: string, reason: "session-gone") => void;
    persistedMutationUnavailableReason?: string;
  }) => {
    mockDeleteDialogProps(props);

    if (!props.open || !props.sessionId) {
      return null;
    }
    const deletedSessionId = props.sessionId;

    return (
      <div data-testid="delete-session-dialog">
        <span data-testid="dialog-session-id">{deletedSessionId}</span>
        <button
          type="button"
          disabled={Boolean(props.persistedMutationUnavailableReason)}
          onClick={() => {
            props.departureCommand?.(deletedSessionId, "session-gone");
            props.onOpenChange(false);
          }}
        >
          Confirm Delete
        </button>
      </div>
    );
  },
}));

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
    useLocation: () => ({ pathname: mockLocationPathname, search: "", hash: mockLocationHash }),
  };
});

const createSession = (overrides: Partial<ChatSessionResponse>): ChatSessionResponse => ({
  id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  title: "Session One",
  created_at: "2024-01-01T00:00:00.000Z",
  last_activity: "2024-01-01T00:00:00.000Z",
  revision: trustedSessionRevision(1),
  ...overrides,
});

const baseSessions: ChatSessionResponse[] = [
  createSession({ id: buildSessionId("session-1"), title: "Session One" }),
  createSession({ id: buildSessionId("session-2"), title: "Second Session" }),
];
const sessionOnePath = `/chat/${buildSessionId("session-1")}`;
const sessionTwoPath = `/chat/${buildSessionId("session-2")}`;

const createHookReturn = (overrides: Partial<UseChatSessionsResult> = {}): UseChatSessionsResult => ({
  sessions: baseSessions,
  isLoading: false,
  fetchNextPage: vi.fn(),
  hasNextPage: false,
  isFetchingNextPage: false,
  ...overrides,
});

describe("ChatSessionList", () => {
  beforeEach(() => {
    mockUseChatSessions.mockReset();
    mockUseUserSetting.mockReset();
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: { chat: { session_display: { show_session_message_count: false, show_session_preview: false } } },
      },
    });
    mockNavigate.mockReset();
    mockConfirmNavigation.mockReset();
    mockConfirmNavigation.mockImplementation((action) => action());
    mockFormatDisplay.mockClear();
    mockDeleteDialogProps.mockClear();
    mockSidebarTitleEditorProps.mockClear();
    mockAvailabilitySessionId.mockClear();
    mockDepartureCommand.mockReset();
    mockLocationPathname = "/chat";
    mockLocationHash = "";
    mockMutationAvailability = SESSION_MUTATION_AVAILABILITY.AVAILABLE;
  });

  it("displays loading indicator when sessions are being fetched", () => {
    mockUseChatSessions.mockReturnValue(
      createHookReturn({
        isLoading: true,
        sessions: [],
      }),
    );

    render(<ChatSessionList departureCommand={mockDepartureCommand} />);

    expect(screen.getByText("Loading sessions...")).toBeInTheDocument();
  });

  it("navigates to a session when an entry is clicked", async () => {
    const user = userEvent.setup();
    const onNavigate = vi.fn();
    mockUseChatSessions.mockReturnValue(createHookReturn());

    render(<ChatSessionList onNavigate={onNavigate} />);

    await user.click(screen.getByText("Session One"));

    expect(mockNavigate).toHaveBeenCalledWith(sessionOnePath);
    expect(onNavigate).toHaveBeenCalled();
  });

  it.each(["", "#outline"])("keeps the current session selected and guarded with fragment %j", (hash) => {
    mockUseChatSessions.mockReturnValue(createHookReturn());
    mockLocationPathname = sessionOnePath;
    mockLocationHash = hash;

    render(<ChatSessionList />);

    const sessionLink = screen.getByRole("link", { name: /Session One/ });
    expect(sessionLink).toHaveAttribute("aria-current", "page");
    expect(sessionLink.closest('[data-testid="chat-session-row"]')).toHaveClass(
      "bg-primary",
      "text-primary-foreground",
    );
    expect(mockAvailabilitySessionId).toHaveBeenCalledWith(buildSessionId("session-1"));
  });

  it("enters edit mode and prevents navigation until editing finishes", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue(createHookReturn());

    render(<ChatSessionList departureCommand={mockDepartureCommand} />);

    const editButtons = screen.getAllByTitle("Edit title");
    await user.click(editButtons[0]);

    expect(screen.getByTestId(`sidebar-title-editor-${buildSessionId("session-1")}`)).toBeInTheDocument();

    expect(screen.queryByRole("link", { name: /Session One/ })).not.toBeInTheDocument();
    expect(mockNavigate).not.toHaveBeenCalled();

    await user.click(screen.getByTestId(`finish-edit-${buildSessionId("session-1")}`));

    await user.click(screen.getByRole("link", { name: /Session One/ }));

    expect(mockNavigate).toHaveBeenCalledWith(sessionOnePath);
  });

  it("opens session actions without relying on row hover", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue(createHookReturn());

    render(<ChatSessionList departureCommand={mockDepartureCommand} />);

    const actionButtons = screen.getAllByRole("button", { name: "Actions" });
    expect(actionButtons).toHaveLength(2);
    await user.click(actionButtons[0]);
    expect(screen.getByRole("menuitem", { name: "Edit title" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Delete session" })).toBeInTheDocument();
  });

  it("keeps the sidebar overlay notification active while a row menu opens the delete dialog", async () => {
    const user = userEvent.setup();
    const onOverlayOpenChange = vi.fn();
    mockUseChatSessions.mockReturnValue(createHookReturn());

    render(<ChatSessionList onOverlayOpenChange={onOverlayOpenChange} />);

    await user.click(screen.getAllByRole("button", { name: "Actions" })[0]!);
    expect(onOverlayOpenChange).toHaveBeenLastCalledWith("chat-session-actions", true);
    await user.click(screen.getByRole("menuitem", { name: "Delete session" }));
    expect(screen.getByTestId("delete-session-dialog")).toBeInTheDocument();
    expect(onOverlayOpenChange).toHaveBeenLastCalledWith("chat-session-actions", true);

    await user.click(screen.getByText("Confirm Delete"));
    expect(onOverlayOpenChange).toHaveBeenLastCalledWith("chat-session-actions", false);
  });

  it("loads more sessions when show more is clicked and shows loading state", async () => {
    const user = userEvent.setup();
    const fetchNextPage = vi.fn();
    mockUseChatSessions.mockReturnValue(
      createHookReturn({
        hasNextPage: true,
        fetchNextPage,
      }),
    );

    const { unmount } = render(<ChatSessionList />);

    const showMoreButton = screen.getByRole("button", { name: "Show More" });
    await user.click(showMoreButton);

    expect(fetchNextPage).toHaveBeenCalled();

    const pendingFetch = vi.fn();
    mockUseChatSessions.mockReturnValue(
      createHookReturn({
        hasNextPage: true,
        isFetchingNextPage: true,
        fetchNextPage: pendingFetch,
      }),
    );

    unmount();
    render(<ChatSessionList />);

    const loadingButton = screen.getByRole("button", { name: "Loading more sessions..." });
    expect(loadingButton).toBeDisabled();
    await user.click(loadingButton);
    expect(pendingFetch).not.toHaveBeenCalled();
  });

  it("passes the selected session to the departure command when it is deleted", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue(createHookReturn());
    mockLocationPathname = sessionTwoPath;

    render(<ChatSessionList departureCommand={mockDepartureCommand} />);

    const deleteButtons = screen.getAllByTitle("Delete session");
    await user.click(deleteButtons[1]);

    const dialog = await screen.findByTestId("delete-session-dialog");
    expect(dialog).toBeInTheDocument();
    expect(screen.getByTestId("dialog-session-id")).toHaveTextContent(buildSessionId("session-2"));

    await user.click(screen.getByText("Confirm Delete"));

    expect(mockDepartureCommand).toHaveBeenCalledWith(buildSessionId("session-2"), "session-gone");
  });

  it("passes maxItems to the sessions hook", () => {
    mockUseChatSessions.mockReturnValue(createHookReturn());

    render(<ChatSessionList maxItems={12} />);

    expect(mockUseChatSessions).toHaveBeenCalledWith({ limit: 12 });
  });

  it("does not navigate when temp chat guard blocks the session change", async () => {
    const user = userEvent.setup();
    mockConfirmNavigation.mockImplementation(() => undefined);
    mockUseChatSessions.mockReturnValue(createHookReturn());

    render(<ChatSessionList />);

    await user.click(screen.getByText("Session One"));

    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("highlights the current session entry based on the route", () => {
    mockUseChatSessions.mockReturnValue(createHookReturn());
    mockLocationPathname = sessionTwoPath;

    render(<ChatSessionList />);

    const activeEntry = screen.getByText("Second Session").closest(".group");
    const inactiveEntry = screen.getByText("Session One").closest(".group");

    expect(activeEntry).toHaveClass("bg-primary", "text-primary-foreground");
    expect(inactiveEntry).not.toHaveClass("bg-primary");
  });

  it.each([
    [true, true, true, true],
    [true, false, true, false],
    [false, true, false, true],
    [false, false, false, false],
  ])(
    "shows session count and preview according to independent settings (%s, %s)",
    (showCount, showPreview, countVisible, previewVisible) => {
      mockUseUserSetting.mockReturnValue({
        setting: {
          settings: {
            chat: { session_display: { show_session_message_count: showCount, show_session_preview: showPreview } },
          },
        },
      });
      mockUseChatSessions.mockReturnValue(
        createHookReturn({
          sessions: [
            createSession({
              id: buildSessionId("session-1"),
              title: "Session One",
              metadata: { message_count: 12, models_used: null },
              preview: "Hello there, this is the preview text",
            }),
          ],
        }),
      );

      render(<ChatSessionList />);

      if (countVisible) {
        expect(screen.getByText("12 messages")).toBeInTheDocument();
      } else {
        expect(screen.queryByText("12 messages")).not.toBeInTheDocument();
      }
      if (previewVisible) {
        expect(screen.getByText("Hello there, this is the preview text")).toBeInTheDocument();
      } else {
        expect(screen.queryByText("Hello there, this is the preview text")).not.toBeInTheDocument();
      }
    },
  );

  it("shows message count and preview when both settings are enabled", () => {
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: { chat: { session_display: { show_session_message_count: true, show_session_preview: true } } },
      },
    });
    mockUseChatSessions.mockReturnValue(
      createHookReturn({
        sessions: [
          createSession({
            id: buildSessionId("session-1"),
            title: "Session One",
            metadata: { message_count: 12, models_used: null },
            preview: "Hello there, this is the preview text",
          }),
        ],
      }),
    );

    render(<ChatSessionList />);

    expect(screen.getByText("12 messages")).toBeInTheDocument();
    expect(screen.getByText("Hello there, this is the preview text")).toBeInTheDocument();
  });

  it("omits message count when metadata is null and shows 0 messages when count is zero", () => {
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: { chat: { session_display: { show_session_message_count: true, show_session_preview: false } } },
      },
    });
    mockUseChatSessions.mockReturnValue(
      createHookReturn({
        sessions: [
          createSession({
            id: buildSessionId("session-1"),
            title: "Session One",
            metadata: null,
            preview: null,
          }),
          createSession({
            id: buildSessionId("session-2"),
            title: "Second Session",
            metadata: { message_count: 0, models_used: null },
            preview: null,
          }),
        ],
      }),
    );

    render(<ChatSessionList />);

    expect(screen.getAllByText(/messages$/)).toHaveLength(1);
    expect(screen.getByText("0 messages")).toBeInTheDocument();

    const sessionRows = screen.getAllByTestId("chat-session-row");
    expect(within(sessionRows[0]).queryByText("No message preview")).not.toBeInTheDocument();
  });

  it.each(["", "#outline"])("blocks current-row mutations with fragment %j", (hash) => {
    mockUseChatSessions.mockReturnValue(createHookReturn());
    mockLocationPathname = sessionOnePath;
    mockLocationHash = hash;
    mockMutationAvailability = SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED;

    const { rerender } = render(<ChatSessionList departureCommand={mockDepartureCommand} />);

    const currentRow = screen.getByText("Session One").closest<HTMLElement>('[data-testid="chat-session-row"]');
    const otherRow = screen.getByText("Second Session").closest<HTMLElement>('[data-testid="chat-session-row"]');
    expect(currentRow).not.toBeNull();
    if (!currentRow || !otherRow) throw new Error("Expected both session rows");
    expect(mockAvailabilitySessionId).toHaveBeenCalledWith(buildSessionId("session-1"));
    expect(within(currentRow).getByRole("button", { name: "Edit title" })).toBeDisabled();
    expect(within(currentRow).getByTestId("chat-session-delete-button")).toBeDisabled();
    expect(within(otherRow).getByRole("button", { name: "Edit title" })).toBeEnabled();
    expect(within(otherRow).getByTestId("chat-session-delete-button")).toBeEnabled();

    mockMutationAvailability = SESSION_MUTATION_AVAILABILITY.AVAILABLE;
    rerender(<ChatSessionList departureCommand={mockDepartureCommand} />);

    expect(within(currentRow).getByRole("button", { name: "Edit title" })).toBeEnabled();
    expect(within(currentRow).getByTestId("chat-session-delete-button")).toBeEnabled();
  });

  it("updates an open current-session editor and delete dialog when the gate closes", async () => {
    const user = userEvent.setup();
    mockUseChatSessions.mockReturnValue(createHookReturn());
    mockLocationPathname = sessionOnePath;

    const { rerender } = render(<ChatSessionList departureCommand={mockDepartureCommand} />);

    await user.click(screen.getAllByTitle("Edit title")[0]);
    mockMutationAvailability = SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED;
    rerender(<ChatSessionList departureCommand={mockDepartureCommand} />);

    expect(screen.getByTestId(`sidebar-title-save-${buildSessionId("session-1")}`)).toBeDisabled();

    await user.click(screen.getByTestId(`finish-edit-${buildSessionId("session-1")}`));
    mockMutationAvailability = SESSION_MUTATION_AVAILABILITY.AVAILABLE;
    rerender(<ChatSessionList departureCommand={mockDepartureCommand} />);
    await user.click(screen.getAllByTestId("chat-session-delete-button")[0]);

    mockMutationAvailability = SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED;
    rerender(<ChatSessionList departureCommand={mockDepartureCommand} />);

    expect(screen.getByRole("button", { name: "Confirm Delete" })).toBeDisabled();
    expect(mockDeleteDialogProps).toHaveBeenLastCalledWith(
      expect.objectContaining({
        sessionId: buildSessionId("session-1"),
        persistedMutationUnavailableReason: "Review the newer chat update before changing this chat.",
      }),
    );
  });
});
