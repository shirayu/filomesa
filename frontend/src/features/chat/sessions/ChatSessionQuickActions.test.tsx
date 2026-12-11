import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@/test/utils/test-utils";
import { ChatSessionQuickActions } from "./ChatSessionQuickActions";

const mockOpenSearch = vi.fn();
const mockTriggerChatHistoryReconciliation = vi.fn().mockResolvedValue(undefined);
const mockNavigate = vi.fn();
const mockConfirmNavigation = vi.fn<(action: () => void) => void>();
let mockLocationPathname = "/chat";
let mockParamsId: string | undefined;

vi.mock("@/features/chat/sessions/chatHistoryReconciliationTrigger", () => ({
  triggerChatHistoryReconciliation: (...args: unknown[]) => mockTriggerChatHistoryReconciliation(...args),
}));

vi.mock("@/hooks/useGlobalSearch", () => ({
  useGlobalSearch: () => ({ openSearch: mockOpenSearch }),
}));

vi.mock("@/hooks/useTempChatNavigationGuard", () => ({
  useTempChatNavigationGuard: () => ({
    confirmNavigation: mockConfirmNavigation,
  }),
}));

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
    useLocation: () => ({ pathname: mockLocationPathname }),
    useParams: () => ({ id: mockParamsId }),
  };
});

describe("ChatSessionQuickActions", () => {
  beforeEach(() => {
    mockOpenSearch.mockReset();
    mockTriggerChatHistoryReconciliation.mockReset();
    mockTriggerChatHistoryReconciliation.mockResolvedValue(undefined);
    mockNavigate.mockReset();
    mockConfirmNavigation.mockReset();
    mockConfirmNavigation.mockImplementation((action) => action());
    mockLocationPathname = "/chat";
    mockParamsId = undefined;
  });

  it("stacks quick actions vertically when the sidebar is collapsed", () => {
    const { container } = render(<ChatSessionQuickActions collapsed />);

    expect(container.firstElementChild).toHaveClass("grid-cols-1");
    expect(container.firstElementChild).not.toHaveClass("grid-cols-4");
    expect(container.querySelectorAll("svg.h-4.w-4")).toHaveLength(4);
  });

  it("opens the global search modal on the chat tab, enabled even with no sessions loaded", async () => {
    const user = userEvent.setup();

    render(<ChatSessionQuickActions />);

    const searchButton = screen.getByRole("button", { name: "Search Messages" });
    expect(searchButton).not.toBeDisabled();

    await user.click(searchButton);

    expect(mockOpenSearch).toHaveBeenCalledWith("chat");
  });

  it("does not navigate to history when temp chat guard blocks the transition", async () => {
    const user = userEvent.setup();
    mockConfirmNavigation.mockImplementation(() => undefined);

    render(<ChatSessionQuickActions />);

    await user.click(screen.getByRole("link", { name: "View All History" }));

    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("navigates to my media from the icon action", async () => {
    const user = userEvent.setup();
    const onNavigate = vi.fn();

    render(<ChatSessionQuickActions onNavigate={onNavigate} />);

    await user.click(screen.getByRole("link", { name: "My Media" }));

    expect(mockNavigate).toHaveBeenCalledWith("/media");
    expect(onNavigate).toHaveBeenCalled();
  });

  it("uses the shared selected appearance and current-page semantics for My Media", () => {
    mockLocationPathname = "/media";

    render(<ChatSessionQuickActions />);

    const mediaLink = screen.getByRole("link", { name: "My Media" });
    expect(mediaLink).toHaveAttribute("aria-current", "page");
    expect(mediaLink).toHaveClass("bg-primary", "text-primary-foreground");
  });

  it("does not include exports in the chat sidebar quick actions", () => {
    render(<ChatSessionQuickActions />);

    expect(screen.queryByRole("link", { name: "Exports" })).not.toBeInTheDocument();
  });

  it("navigates to models from the icon action", async () => {
    const user = userEvent.setup();
    const onNavigate = vi.fn();

    render(<ChatSessionQuickActions onNavigate={onNavigate} />);

    await user.click(screen.getByRole("link", { name: "Models" }));

    expect(mockNavigate).toHaveBeenCalledWith("/models");
    expect(onNavigate).toHaveBeenCalled();
  });
});
