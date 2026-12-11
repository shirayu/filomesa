import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import type { Message } from "@/types/chat";
import { useMessageNavigationCursor } from "./useMessageNavigationCursor";

const mockVListHandle = (overrides: { scrollOffset: number; viewportSize: number }) => ({
  scrollOffset: overrides.scrollOffset,
  viewportSize: overrides.viewportSize,
  // Literal fixed-height-item oracle independent of the implementation under test:
  // item i occupies [i * 100, (i + 1) * 100), so the nearest item to a given offset
  // is simply Math.floor(offset / 100).
  findItemIndex: vi.fn((offset: number) => Math.floor(offset / 100)),
});

const buildMessages = (count: number): Message[] =>
  Array.from({ length: count }, (_, i) => createTestMessage({ id: `m${i}`, role: "user", text: `text ${i}` }));

describe("useMessageNavigationCursor", () => {
  it("anchors the first jump to the item nearest the viewport center", () => {
    const messages = buildMessages(10);
    // 10 items x 100px = 1000px total. scrollOffset=200, viewportSize=400 -> center=400 -> item 4.
    const list = mockVListHandle({ scrollOffset: 200, viewportSize: 400 });
    const onNavigate = vi.fn();
    const { result } = renderHook(() =>
      useMessageNavigationCursor({
        messages,
        vListRef: { current: list },
        remountKey: "boundary-a",
        onNavigate,
      }),
    );

    result.current.jumpToNextMessage();

    expect(onNavigate).toHaveBeenCalledTimes(1);
    expect(onNavigate).toHaveBeenCalledWith(4);
  });

  it("moves the cursor by +/-1 on repeated presses without re-deriving from scroll geometry", () => {
    const messages = buildMessages(10);
    const list = mockVListHandle({ scrollOffset: 200, viewportSize: 400 });
    const onNavigate = vi.fn();
    const { result } = renderHook(() =>
      useMessageNavigationCursor({
        messages,
        vListRef: { current: list },
        remountKey: "boundary-a",
        onNavigate,
      }),
    );

    result.current.jumpToNextMessage(); // anchor -> 4
    // Change the underlying scroll geometry: a naive re-derivation from viewport center
    // would now anchor near item 9, but the cursor must keep moving relative to the
    // previously successful target index (4), not re-read scrollOffset.
    list.scrollOffset = 900;
    result.current.jumpToNextMessage(); // 4 -> 5
    result.current.jumpToNextMessage(); // 5 -> 6
    result.current.jumpToPreviousMessage(); // 6 -> 5

    expect(onNavigate.mock.calls.map((call) => call[0])).toEqual([4, 5, 6, 5]);
  });

  it("is a no-op at the head/tail edge: neither cursor nor scroll changes further", () => {
    const messages = buildMessages(3);
    // center offset lands on the last item (index 2).
    const list = mockVListHandle({ scrollOffset: 150, viewportSize: 100 });
    const onNavigate = vi.fn();
    const { result } = renderHook(() =>
      useMessageNavigationCursor({
        messages,
        vListRef: { current: list },
        remountKey: "boundary-a",
        onNavigate,
      }),
    );

    result.current.jumpToNextMessage(); // anchors at last index (2)
    expect(onNavigate).toHaveBeenLastCalledWith(2);
    onNavigate.mockClear();

    result.current.jumpToNextMessage(); // already at tail: no-op
    expect(onNavigate).not.toHaveBeenCalled();

    result.current.jumpToPreviousMessage(); // 2 -> 1
    expect(onNavigate).toHaveBeenLastCalledWith(1);
    result.current.jumpToPreviousMessage(); // 1 -> 0
    expect(onNavigate).toHaveBeenLastCalledWith(0);
    onNavigate.mockClear();

    result.current.jumpToPreviousMessage(); // already at head: no-op
    expect(onNavigate).not.toHaveBeenCalled();
  });

  it("resets the cursor on a remount boundary change (session/branch switch)", () => {
    const messages = buildMessages(10);
    const list = mockVListHandle({ scrollOffset: 200, viewportSize: 400 });
    const onNavigate = vi.fn();
    const { result, rerender } = renderHook(
      ({ remountKey }: { remountKey: string }) =>
        useMessageNavigationCursor({
          messages,
          vListRef: { current: list },
          remountKey,
          onNavigate,
        }),
      { initialProps: { remountKey: "boundary-a" } },
    );

    result.current.jumpToNextMessage(); // anchor -> 4
    expect(onNavigate).toHaveBeenLastCalledWith(4);

    rerender({ remountKey: "boundary-b" });
    onNavigate.mockClear();

    // A different viewport position after the switch re-anchors instead of continuing from 4.
    list.scrollOffset = 0;
    result.current.jumpToNextMessage();
    expect(onNavigate).toHaveBeenCalledWith(2); // center offset 200 -> item 2
  });

  it("re-anchors after a user scroll resets the cursor", () => {
    const messages = buildMessages(10);
    const list = mockVListHandle({ scrollOffset: 200, viewportSize: 400 });
    const onNavigate = vi.fn();
    const { result } = renderHook(() =>
      useMessageNavigationCursor({
        messages,
        vListRef: { current: list },
        remountKey: "boundary-a",
        onNavigate,
      }),
    );

    result.current.jumpToNextMessage(); // anchor -> 4
    result.current.resetCursor();
    onNavigate.mockClear();

    // The user has moved the viewport before pressing the shortcut again.
    list.scrollOffset = 700;
    result.current.jumpToNextMessage(); // re-anchor from center 900 -> 9

    expect(onNavigate).toHaveBeenCalledWith(9);
  });

  it("resets the cursor when its message identity no longer exists (deletion/shrink), but survives a plain append", () => {
    const initialMessages = buildMessages(10);
    const list = mockVListHandle({ scrollOffset: 200, viewportSize: 400 });
    const onNavigate = vi.fn();
    const { result, rerender } = renderHook(
      ({ messages }: { messages: Message[] }) =>
        useMessageNavigationCursor({
          messages,
          vListRef: { current: list },
          remountKey: "boundary-a",
          onNavigate,
        }),
      { initialProps: { messages: initialMessages } },
    );

    result.current.jumpToNextMessage(); // anchor -> index 4 (message id "m4")
    expect(onNavigate).toHaveBeenLastCalledWith(4);

    // Plain append: message at index 4 keeps its identity, cursor survives.
    const appended = [...initialMessages, createTestMessage({ id: "m10", role: "user", text: "text 10" })];
    rerender({ messages: appended });
    onNavigate.mockClear();
    result.current.jumpToNextMessage(); // 4 -> 5, no re-anchor
    expect(onNavigate).toHaveBeenCalledWith(5);

    // Removing the message the cursor currently points at (m5) forces a reset.
    const cursorTargetId = appended[5]?.id;
    const withoutCursorTarget = appended.filter((m) => m.id !== cursorTargetId);
    rerender({ messages: withoutCursorTarget });
    onNavigate.mockClear();
    list.scrollOffset = 0;
    result.current.jumpToNextMessage();
    expect(onNavigate).toHaveBeenCalledWith(2); // re-anchored from viewport center, not 5±1
  });
});
