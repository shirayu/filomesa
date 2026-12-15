import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { render, screen } from "@/test/utils/test-utils";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { ChatSessionList } from "./ChatSessionList";
import { SESSION_MUTATION_AVAILABILITY } from "./chatSaveCoordinator";

const mocks = vi.hoisted(() => ({
  onOverlayOpenChange: vi.fn(),
  useInfiniteChatSessionList: vi.fn(),
}));

vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  useInfiniteChatSessionList: mocks.useInfiniteChatSessionList,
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
vi.mock("./useSessionMutationAvailability", () => ({
  useSessionMutationAvailability: () => SESSION_MUTATION_AVAILABILITY.AVAILABLE,
}));
vi.mock("./DeleteSessionButton", () => ({
  DeleteSessionButton: ({ onDelete }: { onDelete: () => void }) => (
    <button type="button" onClick={onDelete}>
      Delete
    </button>
  ),
}));
vi.mock("./DeleteSessionDialog", () => ({
  DeleteSessionDialog: ({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) =>
    open ? (
      <div data-testid="delete-session-dialog">
        <button type="button" onClick={() => onOpenChange(false)}>
          Confirm Delete
        </button>
      </div>
    ) : null,
}));

const session: ChatSessionResponse = {
  id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  title: "Session One",
  created_at: "2024-01-01T00:00:00.000Z",
  last_activity: "2024-01-01T00:00:00.000Z",
  revision: trustedSessionRevision(1),
};

describe("ChatSessionList overlay notifications", () => {
  it("keeps notification active while a row menu opens the delete dialog", async () => {
    const user = userEvent.setup();
    mocks.onOverlayOpenChange.mockClear();
    mocks.useInfiniteChatSessionList.mockReturnValue({
      sessions: [session],
      isLoading: false,
      fetchNextPage: vi.fn(),
      hasNextPage: false,
      isFetchingNextPage: false,
    });

    render(<ChatSessionList onOverlayOpenChange={mocks.onOverlayOpenChange} />);

    await user.click(screen.getByRole("button", { name: "Actions" }));
    expect(mocks.onOverlayOpenChange).toHaveBeenLastCalledWith("chat-session-actions", true);
    const callsBeforeTransition = mocks.onOverlayOpenChange.mock.calls.length;
    await user.click(screen.getByRole("menuitem", { name: "Delete session" }));
    expect(screen.getByTestId("delete-session-dialog")).toBeInTheDocument();
    expect(mocks.onOverlayOpenChange.mock.calls.slice(callsBeforeTransition)).not.toContainEqual([
      "chat-session-actions",
      false,
    ]);
    expect(mocks.onOverlayOpenChange).toHaveBeenLastCalledWith("chat-session-actions", true);
    await user.click(screen.getByText("Confirm Delete"));
    expect(mocks.onOverlayOpenChange).toHaveBeenLastCalledWith("chat-session-actions", false);
  });
});
