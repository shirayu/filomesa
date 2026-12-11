import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { lazy, type ReactNode, Suspense } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ChatSessionList } from "@/features/chat/sessions/ChatSessionList";
import { ChatSessionQuickActions } from "@/features/chat/sessions/ChatSessionQuickActions";
import { useNavigationActive } from "@/hooks/useNavigationActive";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { NavigationItemRenderer } from "./NavigationItem";

const sessionId = buildSessionId("session-1");
const sessions: ChatSessionResponse[] = [
  {
    id: sessionId,
    user_id: buildUserId("user-1"),
    title: "Session One",
    created_at: "2024-01-01T00:00:00.000Z",
    last_activity: "2024-01-01T00:00:00.000Z",
    revision: trustedSessionRevision(1),
  },
];

vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  useInfiniteChatSessionList: () => ({
    sessions,
    isLoading: false,
    fetchNextPage: vi.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
}));

vi.mock("virtua", async () => import("@/test/mocks/virtua"));

vi.mock("@/hooks/useTempChatNavigationGuard", () => ({
  useTempChatNavigationGuard: () => ({
    confirmNavigation: (action: () => void) => action(),
  }),
}));

vi.mock("@/hooks/useGlobalSearch", () => ({
  useGlobalSearch: () => ({ openSearch: vi.fn() }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: {
      settings: { chat: { session_display: { show_session_message_count: false, show_session_preview: false } } },
    },
  }),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({ formatDisplay: () => "" }),
}));

vi.mock("@/features/chat/sessions/useSessionMutationAvailability", () => ({
  useSessionMutationAvailability: () => "available",
}));

vi.mock("@/features/chat/sessions/SidebarTitleEditor", () => ({
  SidebarTitleEditor: ({ title }: { title: string }) => <span>{title}</span>,
}));

vi.mock("@/features/chat/sessions/DeleteSessionDialog", () => ({
  DeleteSessionDialog: () => null,
}));

const icon = () => <span />;

let releaseLazyPage: () => void = () => undefined;

// The destination chunk stays pending until the test releases it, like a slow lazy route import.
const createPendingPage = (name: string) => {
  const gate = new Promise<void>((resolve) => {
    releaseLazyPage = resolve;
  });
  return lazy(async () => {
    await gate;
    return { default: () => <div>{name}</div> };
  });
};

const renderWithPendingRoute = (path: string, nav: ReactNode, initialEntry: string) => {
  const PendingPage = createPendingPage("lazy page");
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      {nav}
      <Suspense fallback={<div>route loading</div>}>
        <Routes>
          <Route path="/chat" element={<div>chat page</div>} />
          <Route path={path} element={<PendingPage />} />
        </Routes>
      </Suspense>
    </MemoryRouter>,
  );
};

const SidebarLink = () => {
  const { isActive } = useNavigationActive();
  return <NavigationItemRenderer item={{ label: "History", icon, href: "/history" }} isActive={isActive} />;
};

describe("navigation while the destination route is still loading", () => {
  beforeEach(() => {
    releaseLazyPage = () => undefined;
  });

  it("keeps a sidebar link inactive until the lazy page is shown", async () => {
    const user = userEvent.setup();
    renderWithPendingRoute("/history", <SidebarLink />, "/chat");

    await user.click(screen.getByRole("link", { name: "History" }));

    expect(screen.getByText("chat page")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "History" })).not.toHaveAttribute("aria-current");

    await act(async () => releaseLazyPage());

    expect(await screen.findByText("lazy page")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "History" })).toHaveAttribute("aria-current", "page");
  });

  it("keeps the quick action inactive until the lazy page is shown", async () => {
    const user = userEvent.setup();
    renderWithPendingRoute("/chat/history", <ChatSessionQuickActions />, "/chat");

    const link = screen.getByRole("link", { name: "View All History" });
    await user.click(link);

    expect(screen.getByText("chat page")).toBeInTheDocument();
    expect(link).not.toHaveClass("bg-accent");

    await act(async () => releaseLazyPage());

    expect(await screen.findByText("lazy page")).toBeInTheDocument();
    expect(link).toHaveClass("bg-primary", "text-primary-foreground");
  });

  it("keeps the session row inactive until the lazy page is shown", async () => {
    const user = userEvent.setup();
    renderWithPendingRoute(`/chat/${sessionId}`, <ChatSessionList />, "/chat");

    await user.click(screen.getByText("Session One"));

    expect(screen.getByText("chat page")).toBeInTheDocument();
    expect(screen.getByText("Session One").closest(".group")).not.toHaveClass("bg-accent");

    await act(async () => releaseLazyPage());

    expect(await screen.findByText("lazy page")).toBeInTheDocument();
    expect(screen.getByText("Session One").closest(".group")).toHaveClass("bg-primary", "text-primary-foreground");
  });
});
