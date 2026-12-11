import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MessageListEdgeJumpButtons } from "./MessageListEdgeJumpButtons";

const mockUseMediaQuery = vi.hoisted(() => vi.fn(() => false));

vi.mock("@/hooks/useMediaQuery", () => ({
  useMediaQuery: mockUseMediaQuery,
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const TOP = "chat.messageNavigation.jumpToTop";
const BOTTOM = "chat.messageNavigation.jumpToBottom";

describe("MessageListEdgeJumpButtons", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseMediaQuery.mockReturnValue(false);
  });

  const renderButtons = (onScrollToEdge = vi.fn()) =>
    render(<MessageListEdgeJumpButtons onScrollToEdge={onScrollToEdge} />);

  it("renders nothing at the desktop breakpoint", () => {
    mockUseMediaQuery.mockReturnValue(true);
    renderButtons();

    expect(screen.queryByTestId("message-list-edge-jump-buttons")).not.toBeInTheDocument();
  });

  it("requests the tapped edge below the desktop breakpoint", () => {
    const onScrollToEdge = vi.fn();
    renderButtons(onScrollToEdge);

    fireEvent.click(screen.getByRole("button", { name: TOP }));
    fireEvent.click(screen.getByRole("button", { name: BOTTOM }));

    expect(onScrollToEdge.mock.calls).toEqual([["first"], ["last"]]);
  });
});
