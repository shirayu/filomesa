import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { SESSION_OPEN_SCROLL_POSITION, type SessionOpenScrollPosition } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { useMessageScroll } from "./useMessageScroll";

const mockVListHandle = () => ({
  scrollToIndex: vi.fn(),
  scrollOffset: 100,
  scrollSize: 1000,
  viewportSize: 400,
});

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
  messages.map((message) => ({ ...message, session_id: sessionId }));

type InitialPositionProps = {
  messages: Message[];
  scrollBoundaryKey: ReturnType<typeof createSessionChatBoundaryKey>;
  sessionOpenScrollPosition: SessionOpenScrollPosition;
};

const renderInitialPositionHook = (initialProps: InitialPositionProps) => {
  const mock = mockVListHandle();
  const rendered = renderHook<ReturnType<typeof useMessageScroll>, InitialPositionProps>(
    ({ messages, scrollBoundaryKey, sessionOpenScrollPosition }) => {
      const hookResult = useMessageScroll(messages, false, null, {
        scrollBoundaryKey,
        sessionOpenScrollPosition,
      });
      // @ts-expect-error - Mocking VListHandle
      hookResult.vListRef.current = mock;
      return hookResult;
    },
    { initialProps },
  );
  return { mock, ...rendered };
};

describe("useMessageScroll - initial session position", () => {
  beforeEach(() => {
    vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((callback) => {
      callback(0);
      return 0;
    });
    vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it("applies bottom position once when full history opens at the bottom", () => {
    const oldMessages = persistMessages(createTempConversation(), buildSessionId("session-1"));
    const nextMessages = persistMessages(
      [
        ...createTempConversation(),
        createTestMessage({
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Loaded history" }],
          parent_chat_message_id: "msg2",
          session_id: null,
        }),
      ],
      buildSessionId("session-2"),
    );
    const nextBoundaryKey = createSessionChatBoundaryKey(buildSessionId("session-2"));
    const { mock, rerender } = renderInitialPositionHook({
      messages: oldMessages,
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.BOTTOM,
    });

    mock.scrollToIndex.mockClear();
    rerender({
      messages: oldMessages,
      scrollBoundaryKey: nextBoundaryKey,
      sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.BOTTOM,
    });
    rerender({
      messages: [],
      scrollBoundaryKey: nextBoundaryKey,
      sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.BOTTOM,
    });
    rerender({
      messages: nextMessages,
      scrollBoundaryKey: nextBoundaryKey,
      sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.BOTTOM,
    });

    expect(mock.scrollToIndex).toHaveBeenCalledTimes(1);
    expect(mock.scrollToIndex).toHaveBeenCalledWith(nextMessages.length - 1, { align: "end" });
  });

  it("preserves the current position for temporary-to-saved identity promotion", () => {
    const temporaryMessages = createTempConversation();
    const savedMessages = persistMessages(temporaryMessages, buildSessionId("session-1"));
    const { mock, rerender } = renderInitialPositionHook({
      messages: temporaryMessages,
      scrollBoundaryKey: CHAT_BOUNDARY_KEYS.temp,
      sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.BOTTOM,
    });

    mock.scrollToIndex.mockClear();
    rerender({
      messages: savedMessages,
      scrollBoundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.BOTTOM,
    });

    expect(mock.scrollToIndex).not.toHaveBeenCalled();
  });
});
