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

type MessageScrollProps = { msgs: Message[]; streamingId: string | null };
type LoadingScrollProps = { isLoading: boolean; streamingMessageId: string | null };

describe("useMessageScroll - user-scroll pause", () => {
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

  it("should pause auto-scroll when user scrolls away during streaming", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];

    const mock = mockVListHandle({ scrollOffset: 100, scrollSize: 1000, viewportSize: 400 });

    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs, streamingId }) => {
        const hookResult = useMessageScroll(msgs, false, streamingId);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages, streamingId: null } },
    );

    rerender({ msgs: messages, streamingId: "msg2" });

    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });

    expect(result.current.isAutoScrollPaused).toBe(true);

    // Add a new streaming message — auto-scroll should remain paused
    mock.scrollToIndex.mockClear();
    mock.scrollTo.mockClear();
    const newMessages = [...messages, createTestMessage({ id: "msg2", role: "assistant", text: "Hi" })];
    rerender({ msgs: newMessages, streamingId: "msg2" });

    expect(mock.scrollToIndex).not.toHaveBeenCalled();
    expect(mock.scrollTo).toHaveBeenCalledWith(100);
  });

  it("should keep pause when generation ends (cleared only on next generation start)", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];

    const mock = mockVListHandle({ scrollOffset: 100, scrollSize: 1000, viewportSize: 400 });

    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs, streamingId }) => {
        const hookResult = useMessageScroll(msgs, false, streamingId);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages, streamingId: null } },
    );

    rerender({ msgs: messages, streamingId: "msg2" });

    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);

    // Generation ends — pause is retained so user stays at their scroll position
    mock.scrollToIndex.mockClear();
    rerender({ msgs: messages, streamingId: null });
    expect(result.current.isAutoScrollPaused).toBe(true);
    expect(mock.scrollToIndex).not.toHaveBeenCalled();
  });

  it("should retry the paused offset after a delayed VList layout adjustment", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const mock = mockVListHandle({ scrollOffset: 100, scrollSize: 1000, viewportSize: 400 });
    let restoreCalls = 0;
    mock.scrollTo.mockImplementation((offset: number) => {
      restoreCalls += 1;
      mock.scrollOffset = restoreCalls === 1 ? offset + 800 : offset;
    });

    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs, streamingId }) => {
        const hookResult = useMessageScroll(msgs, false, streamingId);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages, streamingId: null } },
    );

    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);

    act(() => {
      result.current.handleScroll(900);
    });

    rerender({
      msgs: [...messages, createTestMessage({ id: "msg2", role: "assistant", text: "Remote update" })],
      streamingId: null,
    });

    expect(restoreCalls).toBeGreaterThan(1);
    expect(mock.scrollOffset).toBe(100);
  });

  it("should reset pause state when a new generation begins", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];

    const mock = mockVListHandle({ scrollOffset: 100, scrollSize: 1000, viewportSize: 400 });

    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs, streamingId }) => {
        const hookResult = useMessageScroll(msgs, false, streamingId);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages, streamingId: "msg2" } },
    );

    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });

    // End streaming
    rerender({ msgs: messages, streamingId: null });
    mock.scrollToIndex.mockClear();

    // New generation starts (streamingMessageId: null → value)
    const newMessages = [...messages, createTestMessage({ id: "msg3", role: "user", text: "Another" })];
    rerender({ msgs: newMessages, streamingId: "msg3" });

    expect(mock.scrollToIndex).toHaveBeenCalled();
  });

  it("should resume on next generation after pause, using realistic loading→streaming flow", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];

    const mock = mockVListHandle({ scrollOffset: 100, scrollSize: 1000, viewportSize: 400 });

    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs, streamingId }) => {
        const hookResult = useMessageScroll(msgs, false, streamingId);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages, streamingId: null } },
    );

    // Start streaming
    rerender({ msgs: messages, streamingId: "msg2" });

    // User scrolls away during streaming
    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });

    // End streaming
    rerender({ msgs: messages, streamingId: null });
    mock.scrollToIndex.mockClear();

    // New generation starts (streamingMessageId: null → value)
    const msgs2 = [...messages, createTestMessage({ id: "msg3", role: "user", text: "Again" })];
    rerender({ msgs: msgs2, streamingId: "msg3" });

    expect(mock.scrollToIndex).toHaveBeenCalled();
  });

  it("should resume auto-scroll and scroll to bottom when resumeAutoScroll is called", () => {
    const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];

    const mock = mockVListHandle({ scrollOffset: 100, scrollSize: 1000, viewportSize: 400 });

    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessageScrollProps>(
      ({ msgs, streamingId }) => {
        const hookResult = useMessageScroll(msgs, false, streamingId);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { msgs: messages, streamingId: null } },
    );

    rerender({ msgs: messages, streamingId: "msg2" });

    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);

    act(() => {
      result.current.resumeAutoScroll();
    });

    expect(result.current.isAutoScrollPaused).toBe(false);
    expect(mock.scrollToIndex).toHaveBeenCalled();
  });

  it("should handle rapid state changes", () => {
    const mock = mockVListHandle();

    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, LoadingScrollProps>(
      ({ isLoading, streamingMessageId }) => {
        const hookResult = useMessageScroll([], isLoading, streamingMessageId);
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      },
      { initialProps: { isLoading: false, streamingMessageId: null } },
    );

    rerender({ isLoading: true, streamingMessageId: null });
    rerender({ isLoading: true, streamingMessageId: "msg1" });
    rerender({ isLoading: false, streamingMessageId: "msg1" });
    rerender({ isLoading: false, streamingMessageId: null });

    // After the rapid cycle settles, no stale pause state may linger.
    expect(result.current.isAutoScrollPaused).toBe(false);
  });
});
