import userEvent from "@testing-library/user-event";
import { createPortal } from "react-dom";
import { describe, expect, it, vi } from "vitest";
import { ChatSessionList } from "@/features/chat/sessions/ChatSessionList";
import { SESSION_MUTATION_AVAILABILITY } from "@/features/chat/sessions/chatSaveCoordinator";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { fireEvent, render, screen } from "@/test/utils/test-utils";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { ApplicationSidebarSlotsProvider } from "./application-sidebar-slots";
import { Sidebar } from "./Sidebar";

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => ({ user: { username: "alice", role: "user" } }),
}));
vi.mock("./navigation", () => ({
  createNavigationItems: () => [],
  createAdminNavigationItems: () => [],
}));
vi.mock("./sidebar/LogoutDialog", () => ({
  LogoutButton: () => <button type="button">logout</button>,
}));
vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  useInfiniteChatSessionList: () => ({
    sessions: [session()],
    isLoading: false,
    fetchNextPage: vi.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
}));
vi.mock("virtua", async () => import("@/test/mocks/virtua"));
vi.mock("@/hooks/useNavigationActive", () => ({ useNavigationActive: () => ({ isActive: () => false }) }));
vi.mock("@/hooks/useTempChatNavigationGuard", () => ({
  useTempChatNavigationGuard: () => ({ confirmNavigation: (action: () => void) => action() }),
}));
vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: {
      settings: { chat: { session_display: { show_session_message_count: false, show_session_preview: false } } },
    },
  }),
}));
vi.mock("@/lib/datetime", () => ({ useDateTime: () => ({ formatDisplay: () => "formatted date" }) }));
vi.mock("@/features/chat/sessions/useSessionMutationAvailability", () => ({
  useSessionMutationAvailability: () => SESSION_MUTATION_AVAILABILITY.AVAILABLE,
}));
vi.mock("@/features/chat/sessions/DeleteSessionButton", () => ({
  DeleteSessionButton: ({ onDelete }: { onDelete: () => void }) => (
    <button type="button" onClick={onDelete}>
      Delete
    </button>
  ),
}));
vi.mock("@/features/chat/sessions/DeleteSessionDialog", () => ({
  DeleteSessionDialog: ({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) =>
    open
      ? createPortal(
          <div data-testid="delete-session-dialog">
            <button type="button" onClick={() => onOpenChange(false)}>
              Confirm Delete
            </button>
          </div>,
          document.body,
        )
      : null,
}));

function session(): ChatSessionResponse {
  return {
    id: buildSessionId("session-1"),
    user_id: buildUserId("user-1"),
    title: "Session One",
    created_at: "2024-01-01T00:00:00.000Z",
    last_activity: "2024-01-01T00:00:00.000Z",
    revision: trustedSessionRevision(1),
  };
}

const renderSidebar = (isPinned: boolean) =>
  render(
    <ApplicationSidebarSlotsProvider
      value={{
        renderSessionList: (props) => <ChatSessionList {...props} />,
        renderQuickActions: () => null,
      }}
    >
      <Sidebar isPinned={isPinned} onPinnedChange={() => undefined} />
    </ApplicationSidebarSlotsProvider>,
  );

const openPeek = async (user: ReturnType<typeof userEvent.setup>) => {
  await user.hover(screen.getByTestId("sidebar-rail-trigger"));
  expect(screen.getByTestId("sidebar")).toHaveAttribute("data-sidebar-state", "peek");
};

const leaveSidebar = () => fireEvent.pointerLeave(screen.getByTestId("sidebar"), { relatedTarget: document.body });

describe("Sidebar with the real session list overlays", () => {
  it("keeps the peek while the row menu is open and closes it after the menu closes", async () => {
    const user = userEvent.setup();
    renderSidebar(false);
    const sidebar = screen.getByTestId("sidebar");
    await openPeek(user);

    await user.click(screen.getByRole("button", { name: "Actions" }));
    leaveSidebar();
    expect(sidebar).toHaveAttribute("data-sidebar-state", "peek");
    expect(screen.getByRole("menuitem", { name: "Delete session" })).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(sidebar).toHaveAttribute("data-sidebar-state", "rail");
  });

  it("keeps the peek through the menu to delete dialog transition and closes it after the dialog closes", async () => {
    const user = userEvent.setup();
    renderSidebar(false);
    const sidebar = screen.getByTestId("sidebar");
    await openPeek(user);

    await user.click(screen.getByRole("button", { name: "Actions" }));
    leaveSidebar();
    await user.click(screen.getByRole("menuitem", { name: "Delete session" }));
    expect(screen.getByTestId("delete-session-dialog")).toBeInTheDocument();
    expect(sidebar).toHaveAttribute("data-sidebar-state", "peek");

    await user.click(screen.getByText("Confirm Delete"));
    expect(sidebar).toHaveAttribute("data-sidebar-state", "rail");
  });

  it("keeps the peek when the menu is opened and operated from the keyboard", async () => {
    const user = userEvent.setup();
    renderSidebar(false);
    const sidebar = screen.getByTestId("sidebar");
    await openPeek(user);

    screen.getByRole("button", { name: "Actions" }).focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("menuitem", { name: "Delete session" })).toBeInTheDocument();
    leaveSidebar();
    expect(sidebar).toHaveAttribute("data-sidebar-state", "peek");

    await user.keyboard("{ArrowDown}{Enter}");
    expect(screen.getByTestId("delete-session-dialog")).toBeInTheDocument();
    expect(sidebar).toHaveAttribute("data-sidebar-state", "peek");

    await user.click(screen.getByText("Confirm Delete"));
    expect(sidebar).toHaveAttribute("data-sidebar-state", "rail");
  });

  it("does not close the peek when the overlay closes without a suppressed pointer leave", async () => {
    const user = userEvent.setup();
    renderSidebar(false);
    const sidebar = screen.getByTestId("sidebar");
    await openPeek(user);

    await user.click(screen.getByRole("button", { name: "Actions" }));
    await user.keyboard("{Escape}");
    expect(sidebar).toHaveAttribute("data-sidebar-state", "peek");
  });

  it("leaves a pinned sidebar pinned through the overlay lifecycle", async () => {
    const user = userEvent.setup();
    renderSidebar(true);
    const sidebar = screen.getByTestId("sidebar");

    await user.click(screen.getByRole("button", { name: "Actions" }));
    leaveSidebar();
    expect(sidebar).toHaveAttribute("data-sidebar-state", "pinned");
    await user.keyboard("{Escape}");
    expect(sidebar).toHaveAttribute("data-sidebar-state", "pinned");
  });
});
