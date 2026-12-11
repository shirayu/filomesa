import { act, renderHook } from "@testing-library/react";
import type { RefObject } from "react";
import type { VListHandle } from "virtua";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage, testMessageId } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { useMessageJumpTarget } from "./useMessageJumpTarget";

const mockVListHandle = (): Pick<VListHandle, "scrollToIndex"> => ({
  scrollToIndex: vi.fn(),
});

describe("useMessageJumpTarget", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    // Runs on the fake-timer clock (instead of synchronously) so tests can advance
    // Date.now() between retries without triggering unbounded recursion.
    vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((cb) => {
      return window.setTimeout(() => cb(0), 16);
    });
    vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation((id) => {
      clearTimeout(id);
    });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
  });

  it("scrolls to the target message, highlights it, and clears after the timeout", () => {
    const messages: Message[] = [
      createTestMessage({ id: "msg1", role: "user", text: "Hello" }),
      createTestMessage({ id: "msg2", role: "assistant", text: "Hi" }),
    ];
    const list = mockVListHandle();
    const onJumped = vi.fn();

    const { result } = renderHook(() => {
      const vListRef: RefObject<{ scrollToIndex: typeof list.scrollToIndex }> = { current: list };
      return useMessageJumpTarget(messages, vListRef, testMessageId("msg2"), onJumped);
    });

    act(() => {
      vi.advanceTimersByTime(16);
    });

    expect(list.scrollToIndex).toHaveBeenCalledWith(1, { align: "center" });
    expect(result.current.highlightedMessageId).toBe(testMessageId("msg2"));
    expect(onJumped).toHaveBeenCalledTimes(1);

    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(result.current.highlightedMessageId).toBeNull();
  });

  it("gives up and calls onJumped once the timeout elapses when the target id is never found", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const list = mockVListHandle();
    const onJumped = vi.fn();

    const { result } = renderHook(() => {
      const vListRef: RefObject<{ scrollToIndex: typeof list.scrollToIndex }> = { current: list };
      return useMessageJumpTarget(messages, vListRef, buildMessageId("missing"), onJumped);
    });

    expect(list.scrollToIndex).not.toHaveBeenCalled();
    expect(onJumped).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(10000);
    });
    expect(result.current.highlightedMessageId).toBeNull();
    expect(onJumped).toHaveBeenCalledTimes(1);
  });

  it("keeps waiting and scrolls once the target message arrives after messages reload", () => {
    const initialMessages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const list = mockVListHandle();
    const onJumped = vi.fn();

    const { result, rerender } = renderHook(
      ({ messages }: { messages: Message[] }) => {
        const vListRef: RefObject<{ scrollToIndex: typeof list.scrollToIndex }> = { current: list };
        return useMessageJumpTarget(messages, vListRef, testMessageId("msg2"), onJumped);
      },
      { initialProps: { messages: initialMessages } },
    );

    expect(list.scrollToIndex).not.toHaveBeenCalled();
    expect(onJumped).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(5000);
    });
    expect(onJumped).not.toHaveBeenCalled();

    const loadedMessages: Message[] = [
      ...initialMessages,
      createTestMessage({ id: "msg2", role: "assistant", text: "Hi" }),
    ];
    rerender({ messages: loadedMessages });

    act(() => {
      vi.advanceTimersByTime(16);
    });

    expect(list.scrollToIndex).toHaveBeenCalledWith(1, { align: "center" });
    expect(result.current.highlightedMessageId).toBe(testMessageId("msg2"));
    expect(onJumped).toHaveBeenCalledTimes(1);
  });

  it("does nothing when jumpToMessageId is null", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const list = mockVListHandle();
    const onJumped = vi.fn();

    renderHook(() => {
      const vListRef: RefObject<{ scrollToIndex: typeof list.scrollToIndex }> = { current: list };
      return useMessageJumpTarget(messages, vListRef, null, onJumped);
    });

    expect(list.scrollToIndex).not.toHaveBeenCalled();
    expect(onJumped).not.toHaveBeenCalled();
  });
});
