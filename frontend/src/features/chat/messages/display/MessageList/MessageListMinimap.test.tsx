import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import type { Message } from "@/types/chat";
import { MessageListMinimap } from "./MessageListMinimap";

const mockUseMediaQuery = vi.hoisted(() => vi.fn(() => true));

vi.mock("@/hooks/useMediaQuery", () => ({
  useMediaQuery: mockUseMediaQuery,
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => {
    const translations: Record<string, string | ((options?: Record<string, unknown>) => string)> = {
      "chat.parameters.outline.empty": "No messages yet.",
      "chat.parameters.outline.branchPoint": (options) => `${options?.count} branches at this point`,
      "chat.parameters.outline.branchPosition": (options) => `Branch ${options?.position} of ${options?.count}`,
      "chat.parameters.outline.rowLabel": (options) => `Jump to message #${options?.position}`,
      "chat.messageNavigation.jumpToTop": "Jump to top",
      "chat.messageNavigation.jumpToBottom": "Jump to bottom",
      "chat.roles.user": "User",
      "chat.roles.assistant": "Assistant",
    };
    return {
      t: (key: string, options?: Record<string, unknown>) => {
        const translation = translations[key];
        return typeof translation === "function" ? translation(options) : (translation ?? key);
      },
    };
  },
}));

const tree = new ChatTreeBuilder()
  .addRoot({ id: "m1", role: "user", text: "First message" })
  .addChild("m1", { id: "a1", role: "assistant", text: "Second message" })
  .addChild("a1", { id: "m2", role: "user", text: "Original third message" })
  .addChild("a1", { id: "edited-m2", role: "user", text: "Edited third message" })
  .addChild("edited-m2", { id: "a2", role: "assistant", text: "Fourth message" })
  .build();

const getActiveMessages = (leafId: string): Message[] => {
  const nodes: Message[] = [];
  let current = tree.nodeMap.get(testMessageId(leafId));
  while (current) {
    nodes.push(current.message);
    const parentId = current.message.parent_chat_message_id;
    current = parentId ? tree.nodeMap.get(parentId) : undefined;
  }
  return nodes.reverse();
};

const activeMessages = getActiveMessages("a2");

// Mirrors MessageListViewport.tsx: the scroll owner is a sibling of
// MessageListMinimap under the same viewport element, identified by
// data-scroll-owner so useMessageListMinimapHover's querySelector finds the
// same element production does.
const minimapTree = (overrides: Partial<Parameters<typeof MessageListMinimap>[0]> = {}) => (
  <div>
    <div data-scroll-owner="message-list" data-testid="message-list-scroll-owner" />
    <MessageListMinimap
      messages={activeMessages}
      chatTree={tree}
      activeMessageId={testMessageId("a2")}
      onJumpToMessage={vi.fn()}
      onScrollToEdge={vi.fn()}
      {...overrides}
    />
  </div>
);

const renderMinimap = (overrides: Partial<Parameters<typeof MessageListMinimap>[0]> = {}) =>
  render(minimapTree(overrides));

const hoverScrollbar = (clientY = 120) => {
  const scrollOwner = screen.getByTestId("message-list-scroll-owner");
  const rectSpy = vi.spyOn(scrollOwner, "getBoundingClientRect").mockReturnValue({
    x: 0,
    y: 0,
    top: 0,
    right: 100,
    bottom: 400,
    left: 0,
    width: 100,
    height: 400,
    toJSON: () => ({}),
  });
  Object.defineProperties(scrollOwner, {
    offsetWidth: { configurable: true, value: 100 },
    clientWidth: { configurable: true, value: 84 },
  });
  fireEvent.pointerMove(window, { clientX: 99, clientY });
  return { rectSpy, scrollOwner };
};

const rangeFromM1ToA1 = {
  startMessageId: testMessageId("m1"),
  endMessageId: testMessageId("a1"),
  startCoverage: 1,
  endCoverage: 1,
};
const rangeA1Only = {
  startMessageId: testMessageId("a1"),
  endMessageId: testMessageId("a1"),
  startCoverage: 1,
  endCoverage: 1,
};

describe("MessageListMinimap", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseMediaQuery.mockReturnValue(true);
    Element.prototype.scrollIntoView = vi.fn();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("renders no interactive trigger below the desktop breakpoint", () => {
    mockUseMediaQuery.mockReturnValue(false);
    renderMinimap();

    expect(screen.queryByTestId("message-list-minimap")).not.toBeInTheDocument();
    expect(screen.queryByTestId("message-list-minimap-trigger")).not.toBeInTheDocument();
  });

  it("renders no trigger when the active branch has fewer than two messages", () => {
    const oneMessage = getActiveMessages("m1");
    renderMinimap({ messages: oneMessage, activeMessageId: testMessageId("m1") });

    expect(screen.queryByTestId("message-list-minimap-trigger")).not.toBeInTheDocument();
  });

  it("opens from pointer hover and stays open while moving into the portal content", () => {
    vi.useFakeTimers();
    renderMinimap();

    hoverScrollbar();
    expect(screen.getByTestId("message-list-minimap-popover")).toBeInTheDocument();
    expect(screen.getByTestId("message-list-minimap")).toHaveClass("pointer-events-none");

    fireEvent.pointerMove(window, { clientX: 50, clientY: 120 });
    act(() => vi.advanceTimersByTime(100));
    const content = screen.getByTestId("message-list-minimap-popover");
    fireEvent.pointerEnter(content);
    act(() => vi.advanceTimersByTime(100));
    expect(screen.getByTestId("message-list-minimap-popover")).toBeInTheDocument();

    fireEvent.pointerLeave(content);
    act(() => vi.advanceTimersByTime(150));
    expect(screen.queryByTestId("message-list-minimap-popover")).not.toBeInTheDocument();
  });

  it("closes after pointer hover leaves even when the popover still has focus", () => {
    vi.useFakeTimers();
    renderMinimap();
    const trigger = screen.getByTestId("message-list-minimap-trigger");

    hoverScrollbar();
    const content = screen.getByTestId("message-list-minimap-popover");
    fireEvent.focus(content);
    fireEvent.pointerMove(window, { clientX: 50, clientY: 120 });

    act(() => vi.advanceTimersByTime(150));
    // Radix restores focus to the trigger while unmounting the content. Keep
    // this event explicit because jsdom does not run that focus restoration.
    fireEvent.focus(trigger);

    expect(screen.queryByTestId("message-list-minimap-popover")).not.toBeInTheDocument();
  });

  it("opens from keyboard focus and jumps from a chronological row", () => {
    const onJumpToMessage = vi.fn();
    renderMinimap({ onJumpToMessage });
    const trigger = screen.getByTestId("message-list-minimap-trigger");

    fireEvent.focus(trigger);
    expect(screen.getByTestId("message-list-minimap-popover")).toBeInTheDocument();
    expect(screen.getAllByRole("button")).toHaveLength(7);
    expect(screen.getByRole("button", { name: /Jump to message #3/ })).toHaveTextContent("Edited third message");

    fireEvent.click(screen.getByRole("button", { name: /Jump to message #3/ }));
    expect(onJumpToMessage).toHaveBeenCalledWith(testMessageId("edited-m2"));
    expect(screen.queryByTestId("message-list-minimap-popover")).not.toBeInTheDocument();
  });

  it("uses role icons and role-specific row backgrounds", () => {
    renderMinimap();
    fireEvent.focus(screen.getByTestId("message-list-minimap-trigger"));

    const userRow = screen.getByRole("button", { name: /Jump to message #1/ });
    const assistantRow = screen.getByRole("button", { name: /Jump to message #2/ });

    expect(userRow).toHaveClass("bg-sky-100/80");
    expect(assistantRow).toHaveClass("bg-amber-100/80");
    expect(userRow).toHaveClass("border-2");
    expect(assistantRow).toHaveClass("border-2");
    expect(userRow).toHaveClass("hover:border-sky-400");
    expect(assistantRow).toHaveClass("hover:border-amber-400");
    expect(userRow).toHaveClass("hover:bg-sky-100/80");
    expect(assistantRow).toHaveClass("hover:bg-amber-100/80");
    expect(userRow.querySelector("svg")).toBeInTheDocument();
    expect(assistantRow.querySelector("svg")).toBeInTheDocument();
    expect(userRow).not.toHaveTextContent("User");
    expect(assistantRow).not.toHaveTextContent("Assistant");

    const branchIndicator = screen.getByRole("img", { name: "Branch 2 of 2" });
    expect(branchIndicator).toHaveTextContent("2/2");
    expect(screen.getAllByRole("img")).toHaveLength(1);
  });

  it("keeps the list bounded for long conversations", () => {
    renderMinimap();

    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));
    expect(screen.getByTestId("message-list-minimap-popover")).toHaveAttribute("data-align", "start");
    expect(screen.getByTestId("message-list-minimap-list-owner")).toHaveClass("max-h-[min(70vh,32rem)]");
  });

  it("opens pointer-entered content using the hovered minimap position", () => {
    renderMinimap();

    hoverScrollbar(120);

    expect(screen.getByTestId("message-list-minimap-popover")).toBeInTheDocument();
  });

  it("rechecks the scrollbar hover region after the viewport is resized", () => {
    vi.useFakeTimers();
    renderMinimap();
    const { rectSpy } = hoverScrollbar();

    expect(screen.getByTestId("message-list-minimap-popover")).toBeInTheDocument();
    rectSpy.mockReturnValue({
      x: 0,
      y: 0,
      top: 0,
      right: 200,
      bottom: 400,
      left: 0,
      width: 200,
      height: 400,
      toJSON: () => ({}),
    });
    fireEvent(window, new Event("resize"));
    act(() => vi.advanceTimersByTime(150));

    expect(screen.queryByTestId("message-list-minimap-popover")).not.toBeInTheDocument();
  });

  it("does not dismiss while a pointer interaction starts on the scrollbar", () => {
    renderMinimap();
    hoverScrollbar();

    fireEvent.pointerDown(document.body, { clientX: 99, clientY: 120, button: 0 });

    expect(screen.getByTestId("message-list-minimap-popover")).toBeInTheDocument();
  });

  it("confirms a visible-range snapshot and scrolls its first row into view on click open", async () => {
    renderMinimap({ visibleMessageRange: rangeFromM1ToA1 });

    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));

    const indicators = screen.getAllByTestId("message-list-minimap-visible-range-indicator");
    expect(indicators).toHaveLength(2);
    await waitFor(() => expect(Element.prototype.scrollIntoView).toHaveBeenCalledWith({ block: "center" }));
  });

  it("renders boundary row indicators shortened by their actual partial coverage instead of faded by opacity", () => {
    const partialRange = {
      startMessageId: testMessageId("m1"),
      endMessageId: testMessageId("a1"),
      startCoverage: 0.5,
      endCoverage: 0.7,
    };
    renderMinimap({ visibleMessageRange: partialRange });

    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));

    const [startIndicator, endIndicator] = screen.getAllByTestId("message-list-minimap-visible-range-indicator");
    expect(startIndicator).toHaveAttribute("data-visible-range-coverage", "0.5");
    expect(endIndicator).toHaveAttribute("data-visible-range-coverage", "0.7");
    expect(startIndicator.style.opacity).toBe("");
    expect(endIndicator.style.opacity).toBe("");
    expect(startIndicator.style.height).toBe("calc(50% + 0.125rem)");
    expect(endIndicator.style.height).toBe("calc(70% + 0.125rem)");
    // The range-start row is clipped at the top, so only its bottom is
    // visible and the bar is anchored to the bottom; the range-end row is
    // clipped at the bottom, so only its top is visible and the bar is
    // anchored to the top.
    expect(startIndicator.style.top).toBe("auto");
    expect(startIndicator.style.bottom).toBe("-0.125rem");
    expect(endIndicator.style.top).toBe("-0.125rem");
    expect(endIndicator.style.bottom).toBe("auto");
  });

  it("confirms the same snapshot from pointer hover open", () => {
    renderMinimap({ visibleMessageRange: rangeFromM1ToA1 });

    hoverScrollbar();

    expect(screen.getAllByTestId("message-list-minimap-visible-range-indicator")).toHaveLength(2);
  });

  it("confirms the same snapshot from keyboard focus open", () => {
    renderMinimap({ visibleMessageRange: rangeFromM1ToA1 });

    fireEvent.focus(screen.getByTestId("message-list-minimap-trigger"));

    expect(screen.getAllByTestId("message-list-minimap-visible-range-indicator")).toHaveLength(2);
  });

  it("follows the visible range prop while open instead of keeping the open-time snapshot fixed", () => {
    const rendered = renderMinimap({ visibleMessageRange: rangeFromM1ToA1 });
    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));
    expect(screen.getAllByTestId("message-list-minimap-visible-range-indicator")).toHaveLength(2);

    rendered.rerender(minimapTree({ visibleMessageRange: rangeA1Only }));

    expect(screen.getAllByTestId("message-list-minimap-visible-range-indicator")).toHaveLength(1);
  });

  it("scrolls the new leading row into view each time the followed range's start row changes while open", async () => {
    const rendered = renderMinimap({ visibleMessageRange: rangeFromM1ToA1 });
    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));
    await waitFor(() => expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(1));

    const rangeStartingAtEditedM2 = {
      startMessageId: testMessageId("edited-m2"),
      endMessageId: testMessageId("a2"),
      startCoverage: 1,
      endCoverage: 1,
    };
    rendered.rerender(minimapTree({ visibleMessageRange: rangeStartingAtEditedM2 }));

    await waitFor(() => expect(Element.prototype.scrollIntoView).toHaveBeenCalledTimes(2));
  });

  it("uses a new range after close and reopen", () => {
    const rendered = renderMinimap({ visibleMessageRange: rangeFromM1ToA1 });
    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));
    expect(screen.getAllByTestId("message-list-minimap-visible-range-indicator")).toHaveLength(2);

    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));
    expect(screen.queryByTestId("message-list-minimap-popover")).not.toBeInTheDocument();

    rendered.rerender(minimapTree({ visibleMessageRange: rangeA1Only }));
    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));

    expect(screen.getAllByTestId("message-list-minimap-visible-range-indicator")).toHaveLength(1);
  });

  it("confirms a snapshot once measurement arrives after an open that started unmeasured", () => {
    const rendered = renderMinimap({ visibleMessageRange: null });
    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));
    expect(screen.queryAllByTestId("message-list-minimap-visible-range-indicator")).toHaveLength(0);

    rendered.rerender(minimapTree({ visibleMessageRange: rangeFromM1ToA1 }));

    expect(screen.getAllByTestId("message-list-minimap-visible-range-indicator")).toHaveLength(2);
  });

  it("does not highlight or auto-scroll when the snapshot's endpoints are missing from the current outline", () => {
    const missingRange = {
      startMessageId: testMessageId("does-not-exist"),
      endMessageId: testMessageId("m2"),
      startCoverage: 1,
      endCoverage: 1,
    };
    renderMinimap({ visibleMessageRange: missingRange });

    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));

    expect(screen.queryAllByTestId("message-list-minimap-visible-range-indicator")).toHaveLength(0);
    expect(Element.prototype.scrollIntoView).not.toHaveBeenCalled();
  });

  it("cancels the pending auto-scroll retry on close", () => {
    const rafSpy = vi.spyOn(globalThis, "requestAnimationFrame").mockReturnValue(999);
    const cancelSpy = vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation(() => undefined);
    // Force the anchor row ref callback to observe a null node so the retry
    // path (rather than the immediate scroll) schedules a frame.
    Element.prototype.scrollIntoView = vi.fn();

    renderMinimap({ visibleMessageRange: rangeFromM1ToA1 });
    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));
    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));

    expect(cancelSpy).toHaveBeenCalled();

    rafSpy.mockRestore();
    cancelSpy.mockRestore();
  });

  it("clears the pending close timer on unmount", () => {
    vi.useFakeTimers();
    const rendered = renderMinimap();

    hoverScrollbar();
    fireEvent.pointerMove(window, { clientX: 50, clientY: 120 });
    act(() => vi.advanceTimersByTime(100));
    fireEvent.pointerLeave(screen.getByTestId("message-list-minimap-popover"));
    const timersWithPendingClose = vi.getTimerCount();

    rendered.unmount();

    // Unmount teardown may schedule its own library timers, but the pending
    // close timer must not outlive the component (it fires after jsdom teardown).
    expect(vi.getTimerCount()).toBeLessThanOrEqual(timersWithPendingClose);
  });

  it("cancels the pending auto-scroll retry on unmount", () => {
    const cancelSpy = vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation(() => undefined);
    vi.spyOn(globalThis, "requestAnimationFrame").mockReturnValue(999);

    const rendered = renderMinimap({ visibleMessageRange: rangeFromM1ToA1 });
    fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));
    rendered.unmount();

    expect(cancelSpy).toHaveBeenCalled();
    cancelSpy.mockRestore();
  });

  describe("edge jump buttons", () => {
    const openPopover = () => fireEvent.click(screen.getByTestId("message-list-minimap-trigger"));

    it("places both buttons in the popover title row, outside the scrolling list", () => {
      renderMinimap();
      openPopover();

      const popover = screen.getByTestId("message-list-minimap-popover");
      const listOwner = screen.getByTestId("message-list-minimap-list-owner");
      const top = screen.getByRole("button", { name: "Jump to top" });
      const bottom = screen.getByRole("button", { name: "Jump to bottom" });
      expect(popover).toContainElement(top);
      expect(listOwner).not.toContainElement(top);
      expect(listOwner).not.toContainElement(bottom);
      expect(top.parentElement?.parentElement).toHaveTextContent("chat.messageNavigation.popoverTitle");
    });

    it.each([
      ["first", "Jump to top"],
      ["last", "Jump to bottom"],
    ] as const)("requests the %s edge and closes the popover", (edge, name) => {
      const onScrollToEdge = vi.fn();
      renderMinimap({ onScrollToEdge });
      openPopover();

      fireEvent.click(screen.getByRole("button", { name }));

      expect(onScrollToEdge).toHaveBeenCalledExactlyOnceWith(edge);
      expect(screen.queryByTestId("message-list-minimap-popover")).not.toBeInTheDocument();
    });
  });
});
