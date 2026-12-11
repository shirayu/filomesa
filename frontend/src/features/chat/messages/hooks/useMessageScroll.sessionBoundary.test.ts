import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { SESSION_OPEN_SCROLL_POSITION } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { useMessageScroll } from "./useMessageScroll";

const mockVListHandle = () => ({
  scrollToIndex: vi.fn(),
  scrollOffset: 100,
  scrollSize: 1000,
  viewportSize: 400,
});
const attachVList = (
  hookResult: ReturnType<typeof useMessageScroll>,
  mock: ReturnType<typeof mockVListHandle> | null,
): ReturnType<typeof useMessageScroll> => {
  // @ts-expect-error - Mocking VListHandle
  hookResult.vListRef.current = mock;
  return hookResult;
};
const createTempConversation = (): Message[] => [
  createTestMessage({ id: "msg1", role: "user", text: "Hello", session_id: null }),
  createTestMessage({
    id: "msg2",
    role: "assistant",
    parts: [{ type: "text", text: "Hi" }],
    parent_chat_message_id: "msg1",
    session_id: null,
  }),
];
const persistMessages = (messages: Message[], sessionId: import("@/types/semantic-types.gen").SessionId): Message[] =>
  messages.map((message) => ({
    ...message,
    session_id: sessionId,
  }));
type SessionScrollProps = { messages: Message[]; streamingMessageId: string | null };
type SessionBoundaryProps = SessionScrollProps & {
  scrollBoundaryKey: ReturnType<typeof createSessionChatBoundaryKey>;
};
type MessagesBoundaryProps = {
  messages: Message[];
  scrollBoundaryKey: ReturnType<typeof createSessionChatBoundaryKey>;
};
type InitialPositionProps = MessagesBoundaryProps & {
  sessionOpenScrollPosition: (typeof SESSION_OPEN_SCROLL_POSITION)[keyof typeof SESSION_OPEN_SCROLL_POSITION];
};
type BoundaryOnlyProps = {
  streamingMessageId: string | null;
  scrollBoundaryKey: ReturnType<typeof createSessionChatBoundaryKey>;
};
describe("useMessageScroll - session boundary", () => {
  beforeEach(() => {
    vi.spyOn(Date, "now").mockImplementation(() => 0);
    vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((cb) => {
      cb(0);
      return 0;
    });
    vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation(() => {});
  });
  afterEach(() => {
    vi.clearAllMocks();
  });
  it("should clear pause when a temporary chat is replaced by saved session history", () => {
    const tempMessages = createTempConversation();
    const savedMessages = persistMessages(tempMessages, buildSessionId("session-1"));
    const mock = mockVListHandle();
    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, SessionScrollProps>(
      ({ messages, streamingMessageId }) => {
        const hookResult = useMessageScroll(messages, false, streamingMessageId);
        return attachVList(hookResult, mock);
      },
      {
        initialProps: {
          messages: tempMessages,
          streamingMessageId: "msg2",
        },
      },
    );
    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);
    rerender({ messages: tempMessages, streamingMessageId: null });
    rerender({ messages: savedMessages, streamingMessageId: null });
    expect(result.current.isAutoScrollPaused).toBe(false);
  });
  it("should clear pause when the scroll boundary changes", () => {
    const messages = createTempConversation();
    const mock = mockVListHandle();
    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, BoundaryOnlyProps>(
      ({ streamingMessageId, scrollBoundaryKey }) => {
        const hookResult = useMessageScroll(messages, false, streamingMessageId, {
          scrollBoundaryKey,
        });
        return attachVList(hookResult, mock);
      },
      {
        initialProps: {
          streamingMessageId: "msg2",
          scrollBoundaryKey: CHAT_BOUNDARY_KEYS.temp,
        },
      },
    );
    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);
    rerender({
      streamingMessageId: null,
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    expect(result.current.isAutoScrollPaused).toBe(false);
  });
  it("should scroll new messages after the scroll boundary restores follow mode", () => {
    const tempMessages = createTempConversation();
    const savedMessages = persistMessages(tempMessages, buildSessionId("session-1"));
    const mock = mockVListHandle();
    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, SessionBoundaryProps>(
      ({ messages, streamingMessageId, scrollBoundaryKey }) => {
        const hookResult = useMessageScroll(messages, false, streamingMessageId, {
          scrollBoundaryKey,
        });
        return attachVList(hookResult, mock);
      },
      {
        initialProps: {
          messages: tempMessages,
          streamingMessageId: "msg2",
          scrollBoundaryKey: CHAT_BOUNDARY_KEYS.temp,
        },
      },
    );
    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);
    rerender({
      messages: savedMessages,
      streamingMessageId: null,
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    mock.scrollToIndex.mockClear();
    rerender({
      messages: [
        ...savedMessages,
        createTestMessage({
          id: "msg3",
          role: "user",
          parts: [{ type: "text", text: "Next" }],
          parent_chat_message_id: "msg2",
          session_id: "session-1",
        }),
      ],
      streamingMessageId: null,
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    expect(mock.scrollToIndex).toHaveBeenCalled();
  });
  it("should suppress saved history replacement after the scroll boundary changes", () => {
    const tempMessages = createTempConversation();
    const savedMessages = persistMessages(tempMessages, buildSessionId("session-1"));
    const mock = mockVListHandle();
    const { rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessagesBoundaryProps>(
      ({ messages, scrollBoundaryKey }) => {
        const hookResult = useMessageScroll(messages, false, null, {
          scrollBoundaryKey,
        });
        return attachVList(hookResult, mock);
      },
      {
        initialProps: {
          messages: tempMessages,
          scrollBoundaryKey: CHAT_BOUNDARY_KEYS.temp,
        },
      },
    );
    mock.scrollToIndex.mockClear();
    rerender({ messages: savedMessages, scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")) });
    expect(mock.scrollToIndex).not.toHaveBeenCalled();
  });
  it("should keep top-position hydration suppressed across old, empty, and full-history renders", () => {
    const oldMessages = persistMessages(createTempConversation(), buildSessionId("session-1"));
    const nextMessages = persistMessages(createTempConversation(), buildSessionId("session-2"));
    const nextBoundaryKey = createSessionChatBoundaryKey(buildSessionId("session-2"));
    const mock = mockVListHandle();
    const { rerender } = renderHook<ReturnType<typeof useMessageScroll>, InitialPositionProps>(
      ({ messages, scrollBoundaryKey, sessionOpenScrollPosition }) => {
        const hookResult = useMessageScroll(messages, false, null, {
          scrollBoundaryKey,
          sessionOpenScrollPosition,
        });
        return attachVList(hookResult, mock);
      },
      {
        initialProps: {
          messages: oldMessages,
          scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
          sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.TOP,
        },
      },
    );
    mock.scrollToIndex.mockClear();
    rerender({
      messages: oldMessages,
      scrollBoundaryKey: nextBoundaryKey,
      sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.TOP,
    });
    rerender({
      messages: [],
      scrollBoundaryKey: nextBoundaryKey,
      sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.TOP,
    });
    rerender({
      messages: nextMessages,
      scrollBoundaryKey: nextBoundaryKey,
      sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.TOP,
    });
    expect(mock.scrollToIndex).not.toHaveBeenCalled();
  });
  it("should suppress saved history hydration after the scroll boundary changes even when message count increases", () => {
    const tempMessages = createTempConversation();
    const savedMessages = persistMessages(
      [
        ...tempMessages,
        createTestMessage({
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Loaded from history" }],
          parent_chat_message_id: "msg2",
          session_id: null,
        }),
      ],
      buildSessionId("session-1"),
    );
    const mock = mockVListHandle();
    const { rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessagesBoundaryProps>(
      ({ messages, scrollBoundaryKey }) => {
        const hookResult = useMessageScroll(messages, false, null, {
          scrollBoundaryKey,
        });
        return attachVList(hookResult, mock);
      },
      {
        initialProps: {
          messages: tempMessages,
          scrollBoundaryKey: CHAT_BOUNDARY_KEYS.temp,
        },
      },
    );
    mock.scrollToIndex.mockClear();
    rerender({ messages: savedMessages, scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")) });
    expect(mock.scrollToIndex).not.toHaveBeenCalled();
  });
  it("should not suppress stale persisted history from a different boundary", () => {
    const tempMessages = createTempConversation();
    const staleMessages = persistMessages(tempMessages, buildSessionId("session-2"));
    const mock = mockVListHandle();
    const { rerender } = renderHook<ReturnType<typeof useMessageScroll>, MessagesBoundaryProps>(
      ({ messages, scrollBoundaryKey }) => {
        const hookResult = useMessageScroll(messages, false, null, {
          scrollBoundaryKey,
        });
        return attachVList(hookResult, mock);
      },
      {
        initialProps: {
          messages: tempMessages,
          scrollBoundaryKey: CHAT_BOUNDARY_KEYS.temp,
        },
      },
    );
    mock.scrollToIndex.mockClear();
    rerender({ messages: staleMessages, scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")) });
    expect(mock.scrollToIndex).toHaveBeenCalledWith(staleMessages.length - 1, { align: "end" });
  });
  it("should not suppress the first new message after a boundary change when history has not loaded yet", () => {
    const tempMessages = createTempConversation();
    const nextMessages = [
      ...tempMessages,
      createTestMessage({
        id: "msg3",
        role: "user",
        parts: [{ type: "text", text: "Next" }],
        parent_chat_message_id: "msg2",
        session_id: null,
      }),
    ];
    const mock = mockVListHandle();
    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, SessionBoundaryProps>(
      ({ messages, streamingMessageId, scrollBoundaryKey }) => {
        const hookResult = useMessageScroll(messages, false, streamingMessageId, {
          scrollBoundaryKey,
        });
        return attachVList(hookResult, mock);
      },
      {
        initialProps: {
          messages: tempMessages,
          streamingMessageId: "msg2",
          scrollBoundaryKey: CHAT_BOUNDARY_KEYS.temp,
        },
      },
    );
    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);
    rerender({
      messages: tempMessages,
      streamingMessageId: null,
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    mock.scrollToIndex.mockClear();
    rerender({
      messages: nextMessages,
      streamingMessageId: null,
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    expect(mock.scrollToIndex).toHaveBeenCalledWith(nextMessages.length - 1, { align: "end" });
  });
  it("should retry following after a scheduled scroll misses while VList is remounting", () => {
    const frameCallbacks = new Map<number, FrameRequestCallback>();
    let nextFrameId = 1;
    vi.mocked(globalThis.requestAnimationFrame).mockImplementation((callback) => {
      const id = nextFrameId;
      nextFrameId += 1;
      frameCallbacks.set(id, callback);
      return id;
    });
    vi.mocked(globalThis.cancelAnimationFrame).mockImplementation((id) => {
      frameCallbacks.delete(id);
    });
    const flushNextFrame = () => {
      const entry = frameCallbacks.entries().next().value;
      if (!entry) return;
      const [id, callback] = entry;
      frameCallbacks.delete(id);
      callback(0);
    };
    const tempMessages = createTempConversation();
    const savedMessages = persistMessages(tempMessages, buildSessionId("session-1"));
    const streamingMessages = [
      ...savedMessages,
      createTestMessage({
        id: "msg3",
        role: "assistant",
        parts: [{ type: "text", text: "" }],
        parent_chat_message_id: "msg2",
        session_id: "session-1",
      }),
    ];
    const mock = mockVListHandle();
    let attachVListRef = true;
    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, SessionBoundaryProps>(
      ({ messages, streamingMessageId, scrollBoundaryKey }) => {
        const hookResult = useMessageScroll(messages, false, streamingMessageId, {
          scrollBoundaryKey,
        });
        return attachVList(hookResult, attachVListRef ? mock : null);
      },
      {
        initialProps: {
          messages: tempMessages,
          streamingMessageId: "msg2",
          scrollBoundaryKey: CHAT_BOUNDARY_KEYS.temp,
        },
      },
    );
    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);
    attachVListRef = false;
    rerender({
      messages: savedMessages,
      streamingMessageId: null,
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    expect(result.current.isAutoScrollPaused).toBe(false);
    mock.scrollToIndex.mockClear();
    rerender({
      messages: streamingMessages,
      streamingMessageId: "msg3",
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    act(flushNextFrame);
    expect(mock.scrollToIndex).not.toHaveBeenCalled();
    // Ref callbacks do not trigger a React render. A missed follow scroll must
    // therefore retry after the VList handle becomes available.
    attachVList(result.current, mock);
    act(flushNextFrame);
    expect(mock.scrollToIndex).toHaveBeenCalledWith(streamingMessages.length - 1, { align: "end" });
  });
  it("should keep reapplying follow scroll for multiple frames during follow restoration", () => {
    const frameCallbacks = new Map<number, FrameRequestCallback>();
    let nextFrameId = 1;
    vi.mocked(globalThis.requestAnimationFrame).mockImplementation((callback) => {
      const id = nextFrameId;
      nextFrameId += 1;
      frameCallbacks.set(id, callback);
      return id;
    });
    vi.mocked(globalThis.cancelAnimationFrame).mockImplementation((id) => {
      frameCallbacks.delete(id);
    });
    const flushNextFrame = () => {
      const entry = frameCallbacks.entries().next().value;
      if (!entry) return;
      const [id, callback] = entry;
      frameCallbacks.delete(id);
      callback(0);
    };
    const tempMessages = createTempConversation();
    const savedMessages = persistMessages(tempMessages, buildSessionId("session-1"));
    const streamingMessages = [
      ...savedMessages,
      createTestMessage({
        id: "msg3",
        role: "assistant",
        parts: [{ type: "text", text: "" }],
        parent_chat_message_id: "msg2",
        session_id: "session-1",
      }),
    ];
    const mock = mockVListHandle();
    const { result, rerender } = renderHook<ReturnType<typeof useMessageScroll>, SessionBoundaryProps>(
      ({ messages, streamingMessageId, scrollBoundaryKey }) => {
        const hookResult = useMessageScroll(messages, false, streamingMessageId, {
          scrollBoundaryKey,
        });
        return attachVList(hookResult, mock);
      },
      {
        initialProps: {
          messages: tempMessages,
          streamingMessageId: "msg2",
          scrollBoundaryKey: CHAT_BOUNDARY_KEYS.temp,
        },
      },
    );
    act(() => {
      result.current.handleScroll(600);
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });
    rerender({
      messages: savedMessages,
      streamingMessageId: null,
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    mock.scrollToIndex.mockClear();
    rerender({
      messages: streamingMessages,
      streamingMessageId: "msg3",
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    act(flushNextFrame);
    act(flushNextFrame);
    act(flushNextFrame);
    expect(mock.scrollToIndex.mock.calls.length).toBeGreaterThanOrEqual(3);
    expect(mock.scrollToIndex).toHaveBeenLastCalledWith(streamingMessages.length - 1, { align: "end" });
  });
});
