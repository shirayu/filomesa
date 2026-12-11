import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import type { Message } from "@/types/chat";
import { useMessageScroll } from "./useMessageScroll";

const mockVListHandle = (overrides?: { scrollOffset?: number; scrollSize?: number; viewportSize?: number }) => ({
  scrollToIndex: vi.fn(),
  scrollTo: vi.fn(),
  scrollOffset: overrides?.scrollOffset ?? 900,
  scrollSize: overrides?.scrollSize ?? 1000,
  viewportSize: overrides?.viewportSize ?? 400,
});

type MessageScrollProps = { msgs: Message[] };

describe("useMessageScroll - programmatic navigation intent", () => {
  beforeEach(() => {
    vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((cb) => {
      cb(0);
      return 0;
    });
    vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it("pauses auto-scroll when a programmatic jump leaves the bottom, without a wheel/touch event", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const mock = mockVListHandle({ scrollOffset: 900, scrollSize: 1000, viewportSize: 400 });

    const { result } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs }) => {
        const hookResult = useMessageScroll(msgs, false, null);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages } },
    );

    // A prev-message jump: notify intent (as MessageList does right before scrollToIndex),
    // then simulate the resulting onScroll(offset) call moving the offset upward, away from
    // the bottom -- with no handleUserScrollIntent() call anywhere in this flow.
    act(() => {
      result.current.handleScroll(900); // establish a baseline offset first
      result.current.handleProgrammaticNavigationIntent();
      result.current.handleScroll(100); // scrollToIndex landed far from the bottom
    });

    expect(result.current.isAutoScrollPaused).toBe(true);
  });

  it("does not pause when there is no scroll notification at all (plain re-render, no jump, no user gesture)", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const mock = mockVListHandle({ scrollOffset: 900, scrollSize: 1000, viewportSize: 400 });

    const { result } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs }) => {
        const hookResult = useMessageScroll(msgs, false, null);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages } },
    );

    act(() => {
      result.current.handleScroll(900);
      result.current.handleScroll(100); // offset drop with no notification: not attributable
    });

    expect(result.current.isAutoScrollPaused).toBe(false);
  });

  it("keeps the jumped-to target offset when messages are appended after a bottom-leaving jump", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const mock = mockVListHandle({ scrollOffset: 900, scrollSize: 1000, viewportSize: 400 });

    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs }) => {
        const hookResult = useMessageScroll(msgs, false, null);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages } },
    );

    act(() => {
      result.current.handleScroll(900);
      result.current.handleProgrammaticNavigationIntent();
      result.current.handleScroll(150); // jump lands here, far from the bottom
    });
    expect(result.current.isAutoScrollPaused).toBe(true);

    mock.scrollToIndex.mockClear();
    mock.scrollTo.mockClear();
    const newMessages = [...messages, createTestMessage({ id: "msg2", role: "assistant", text: "Reply" })];
    rerender({ msgs: newMessages });

    // The follow-suppression contract: no jump back to the bottom, and the paused-offset
    // restore uses the actual jump target offset (150), not the pre-jump offset (900).
    expect(mock.scrollToIndex).not.toHaveBeenCalled();
    expect(mock.scrollTo).toHaveBeenCalledWith(150);
  });

  it("updates the restored offset for a second programmatic jump while already paused", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const mock = mockVListHandle({ scrollOffset: 900, scrollSize: 1000, viewportSize: 400 });

    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs }) => {
        const hookResult = useMessageScroll(msgs, false, null);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages } },
    );

    act(() => {
      result.current.handleScroll(900);
      result.current.handleProgrammaticNavigationIntent();
      result.current.handleScroll(150);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);

    // A further jump (e.g. another "previous message" press) while already paused.
    act(() => {
      result.current.handleProgrammaticNavigationIntent();
      result.current.handleScroll(50);
    });

    mock.scrollTo.mockClear();
    const newMessages = [...messages, createTestMessage({ id: "msg2", role: "assistant", text: "Reply" })];
    rerender({ msgs: newMessages });

    expect(mock.scrollTo).toHaveBeenCalledWith(50);
  });
});
