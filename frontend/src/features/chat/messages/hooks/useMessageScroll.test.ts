import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { useMessageScroll } from "./useMessageScroll";

describe("useMessageScroll", () => {
  beforeEach(() => {
    // Make requestAnimationFrame synchronous so scroll assertions work without
    // awaiting real animation frames.
    vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((cb) => {
      cb(0);
      return 0;
    });
    vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  const mockVListHandle = () => ({
    scrollToIndex: vi.fn(),
    scrollOffset: 900,
    scrollSize: 1000,
    viewportSize: 400,
  });

  type MessagesProps = { messages: Message[] };
  type StreamingProps = { streamingMessageId: string | null };

  describe("initialization", () => {
    it("should return vListRef, scrollToBottom, and scroll state", () => {
      const { result } = renderHook(() => useMessageScroll([], false, null));

      expect(result.current.vListRef).toBeDefined();
      expect(result.current.vListRef.current).toBeNull();
      expect(result.current.scrollToBottom).toBeInstanceOf(Function);
      expect(result.current.isAutoScrollPaused).toBe(false);
      expect(result.current.resumeAutoScroll).toBeInstanceOf(Function);
      expect(result.current.handleScroll).toBeInstanceOf(Function);
    });
  });

  describe("scrollToBottom", () => {
    it("should call scrollToIndex on the VList handle", () => {
      const messages = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
      const { result } = renderHook(() => useMessageScroll(messages, false, null));

      const mock = mockVListHandle();
      // @ts-expect-error - Mocking VListHandle
      result.current.vListRef.current = mock;

      result.current.scrollToBottom();

      expect(mock.scrollToIndex).toHaveBeenCalledWith(0, { align: "end" });
    });

    it("should not throw if vListRef.current is null", () => {
      const { result } = renderHook(() => useMessageScroll([], false, null));

      expect(() => {
        result.current.scrollToBottom();
      }).not.toThrow();
    });

    it("should be stable across re-renders", () => {
      const { result, rerender } = renderHook(() => useMessageScroll([], false, null));

      const first = result.current.scrollToBottom;
      rerender();

      expect(result.current.scrollToBottom).toBe(first);
    });
  });

  describe("automatic scrolling", () => {
    it("should scroll when messages are added", () => {
      const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
      const mock = mockVListHandle();

      const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessagesProps>(
        ({ messages }) => {
          const hookResult = useMessageScroll(messages, false, null);
          // @ts-expect-error - Mocking VListHandle
          hookResult.vListRef.current = mock;
          return hookResult;
        },
        { initialProps: { messages } },
      );

      void result;
      mock.scrollToIndex.mockClear();

      const newMessages: Message[] = [
        ...messages,
        createTestMessage({ id: "msg2", role: "assistant", text: "Hi there" }),
      ];
      rerender({ messages: newMessages });

      expect(mock.scrollToIndex).toHaveBeenCalled();
    });

    it("should not scroll when saved history hydrates after refresh", () => {
      const mock = mockVListHandle();

      const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessagesProps>(
        ({ messages }) => {
          const hookResult = useMessageScroll(messages, false, null);
          // @ts-expect-error - Mocking VListHandle
          hookResult.vListRef.current = mock;
          return hookResult;
        },
        { initialProps: { messages: [] } },
      );

      void result;
      mock.scrollToIndex.mockClear();

      const savedMessages: Message[] = [
        createTestMessage({ id: "msg1", role: "user", text: "Persisted", session_id: "session-1" }),
        createTestMessage({
          id: "msg2",
          role: "assistant",
          parts: [{ type: "text", text: "Welcome back" }],
          parent_chat_message_id: "msg1",
          session_id: "session-1",
        }),
      ];
      rerender({ messages: savedMessages });

      expect(mock.scrollToIndex).not.toHaveBeenCalled();
    });

    it("should not scroll when only isLoading changes (scroll is driven by streamingMessageId)", () => {
      const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
      const mock = mockVListHandle();

      const { result, rerender } = renderHook(
        ({ isLoading }) => {
          const hookResult = useMessageScroll(messages, isLoading, null);
          // @ts-expect-error - Mocking VListHandle
          hookResult.vListRef.current = mock;
          return hookResult;
        },
        { initialProps: { isLoading: false } },
      );

      void result;
      mock.scrollToIndex.mockClear();
      rerender({ isLoading: true });

      expect(mock.scrollToIndex).not.toHaveBeenCalled();
    });

    it("should scroll when streaming starts", () => {
      const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
      const mock = mockVListHandle();

      const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, StreamingProps>(
        ({ streamingMessageId }) => {
          const hookResult = useMessageScroll(messages, false, streamingMessageId);
          // @ts-expect-error - Mocking VListHandle
          hookResult.vListRef.current = mock;
          return hookResult;
        },
        { initialProps: { streamingMessageId: null } },
      );

      void result;
      mock.scrollToIndex.mockClear();
      rerender({ streamingMessageId: "msg2" });

      expect(mock.scrollToIndex).toHaveBeenCalled();
    });

    it("should retry follow scroll when streaming ends while auto-following", () => {
      const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
      const mock = mockVListHandle();

      const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, StreamingProps>(
        ({ streamingMessageId }) => {
          const hookResult = useMessageScroll(messages, false, streamingMessageId);
          // @ts-expect-error - Mocking VListHandle
          hookResult.vListRef.current = mock;
          return hookResult;
        },
        { initialProps: { streamingMessageId: "msg2" } },
      );

      void result;
      mock.scrollToIndex.mockClear();
      rerender({ streamingMessageId: null });

      expect(mock.scrollToIndex).toHaveBeenCalledWith(0, { align: "end" });
    });

    it("should scroll on mount when streaming is already active", () => {
      const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
      const mock = mockVListHandle();

      renderHook(() => {
        const hookResult = useMessageScroll(messages, false, buildMessageId("msg1"));
        // @ts-expect-error - Mocking VListHandle
        hookResult.vListRef.current = mock;
        return hookResult;
      });

      expect(mock.scrollToIndex).toHaveBeenCalled();
    });

    it("should follow streaming content updates after the initial restore frames end", () => {
      const messages: Message[] = [createTestMessage({ id: "msg1", role: "assistant", text: "Hello" })];
      const mock = mockVListHandle();

      const { result, rerender } = renderHook(
        ({ messages }) => {
          const hookResult = useMessageScroll(messages, false, buildMessageId("msg1"));
          // @ts-expect-error - Mocking VListHandle
          hookResult.vListRef.current = mock;
          return hookResult;
        },
        { initialProps: { messages } },
      );

      void result;
      mock.scrollToIndex.mockClear();
      rerender({ messages: [{ ...messages[0], parts: [{ type: "text", text: "Hello after more tokens" }] }] });

      expect(mock.scrollToIndex).toHaveBeenCalledWith(0, { align: "end" });
    });

    it("should not move a reading user's scroll position when a non-stream (remote) message update arrives", () => {
      const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
      const mock = mockVListHandle();
      mock.scrollOffset = 100;
      mock.scrollSize = 1000;
      mock.viewportSize = 400;

      const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessagesProps>(
        ({ messages }) => {
          const hookResult = useMessageScroll(messages, false, null);
          // @ts-expect-error - Mocking VListHandle
          hookResult.vListRef.current = mock;
          return hookResult;
        },
        { initialProps: { messages } },
      );

      // User scrolls away from the bottom while reading, with no stream active.
      act(() => {
        result.current.handleScroll(600);
        result.current.handleUserScrollIntent();
        result.current.handleScroll(100);
      });
      expect(result.current.isAutoScrollPaused).toBe(true);

      mock.scrollToIndex.mockClear();
      const newMessages: Message[] = [
        ...messages,
        createTestMessage({ id: "msg2", role: "assistant", text: "Remote update" }),
      ];
      rerender({ messages: newMessages });

      expect(mock.scrollToIndex).not.toHaveBeenCalled();
    });

    it("should keep following the bottom for a non-stream (remote) message update when already at the bottom", () => {
      const messages: Message[] = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
      const mock = mockVListHandle();

      const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessagesProps>(
        ({ messages }) => {
          const hookResult = useMessageScroll(messages, false, null);
          // @ts-expect-error - Mocking VListHandle
          hookResult.vListRef.current = mock;
          return hookResult;
        },
        { initialProps: { messages } },
      );

      void result;
      mock.scrollToIndex.mockClear();
      const newMessages: Message[] = [
        ...messages,
        createTestMessage({ id: "msg2", role: "assistant", text: "Remote update" }),
      ];
      rerender({ messages: newMessages });

      expect(mock.scrollToIndex).toHaveBeenCalled();
    });
  });
});
