import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { MessageId } from "@/types/semantic-types.gen";
import { useChatState } from "./useChatState";

const chatResponse = (
  id: string,
  text: string,
  parentChatMessageId: MessageId | string | null,
  createdAt: string,
  overrides: Partial<ChatMessageResponse> = {},
): ChatMessageResponse => ({
  id: buildMessageId(id),
  role: "user",
  parts: [{ type: "text", text }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id:
    typeof parentChatMessageId === "string" ? buildMessageId(parentChatMessageId) : parentChatMessageId,
  created_at: createdAt,
  ...overrides,
});

describe("useChatState - loadChatHistory", () => {
  it("should build tree from API nodes and select latest leaf", () => {
    const { result } = renderHook(() => useChatState());
    const messages: ChatMessageResponse[] = [
      {
        id: buildMessageId("root"),
        role: "user",
        parts: [{ type: "text", text: "Root" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("child"),
        role: "assistant",
        parts: [{ type: "text", text: "Child" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("root"),
        created_at: "2024-01-02T00:00:00Z",
      },
      {
        id: buildMessageId("leaf"),
        role: "user",
        parts: [{ type: "text", text: "Leaf" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("child"),
        created_at: "2024-01-03T00:00:00Z",
      },
    ];

    act(() => {
      result.current.loadChatHistory(messages);
    });

    expect(result.current.activeMessageId).toBe(buildMessageId("leaf"));
    expect(result.current.messages.map((msg) => msg.id)).toEqual([
      buildMessageId(buildMessageId("root")),
      buildMessageId(buildMessageId("child")),
      buildMessageId("leaf"),
    ]);
    expect(result.current.chatTree.nodeMap.has(buildMessageId("child"))).toBe(true);
  });

  it("should use preferred active id when provided", () => {
    const { result } = renderHook(() => useChatState());
    const messages: ChatMessageResponse[] = [
      {
        id: buildMessageId("root"),
        role: "user",
        parts: [{ type: "text", text: "Root" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("child"),
        role: "assistant",
        parts: [{ type: "text", text: "Child" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("root"),
        created_at: "2024-01-02T00:00:00Z",
      },
      {
        id: buildMessageId("leaf"),
        role: "user",
        parts: [{ type: "text", text: "Leaf" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("child"),
        created_at: "2024-01-03T00:00:00Z",
      },
    ];

    act(() => {
      result.current.loadChatHistory(messages, buildMessageId("child"));
    });

    expect(result.current.activeMessageId).toBe(buildMessageId("child"));
    expect(result.current.messages.map((msg) => msg.id)).toEqual([
      buildMessageId(buildMessageId("root")),
      buildMessageId(buildMessageId("child")),
    ]);
  });

  it("should handle empty tree gracefully", () => {
    const { result } = renderHook(() => useChatState());

    act(() => {
      result.current.loadChatHistory([]);
    });

    expect(result.current.activeMessageId).toBe(null);
    expect(result.current.messages).toEqual([]);
  });

  it("should fall back to latest leaf messages when active id is invalid", () => {
    const { result } = renderHook(() => useChatState());

    const messages: ChatMessageResponse[] = [
      {
        id: buildMessageId("u1"),
        role: "user",
        parts: [{ type: "text", text: "u1" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
    ];

    act(() => {
      result.current.loadChatHistory(messages);
    });

    expect(result.current.activeMessageId).toBe(buildMessageId("u1"));

    // Try to switch to non-existent message
    act(() => {
      result.current.setActiveMessageId(buildMessageId("non-existent"));
    });

    // State still holds the caller-provided value
    expect(result.current.activeMessageId).toBe(buildMessageId("non-existent"));
    // UI branch selection should gracefully fall back instead of rendering empty
    expect(result.current.messages.map((message) => message.id)).toEqual([buildMessageId("u1")]);
  });

  it("should preserve reasoning parts when loading chat history", () => {
    const { result } = renderHook(() => useChatState());
    const messages: ChatMessageResponse[] = [
      {
        id: buildMessageId("assistant-1"),
        role: "assistant",
        parts: [
          { type: "text", text: "Answer content" },
          { type: "reasoning", thinking: "Reasoning content" },
        ],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
        generation_request: {
          model: "gpt-4",
        },
      },
    ];

    act(() => {
      result.current.loadChatHistory(messages);
    });

    expect(result.current.messages).toHaveLength(1);
    expect(extractDisplayText(result.current.messages[0])).toBe("Answer content");
    expect(result.current.messages[0]?.parts).toContainEqual({ type: "reasoning", thinking: "Reasoning content" });
  });

  it("should fall back to newest leaf branch when active id is invalid in multi-branch tree", () => {
    const { result } = renderHook(() => useChatState());
    const messages: ChatMessageResponse[] = [
      {
        id: buildMessageId("root"),
        role: "user",
        parts: [{ type: "text", text: buildMessageId("root") }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("leaf-old"),
        role: "assistant",
        parts: [{ type: "text", text: "old" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("root"),
        created_at: "2024-01-02T00:00:00Z",
      },
      {
        id: buildMessageId("leaf-new"),
        role: "assistant",
        parts: [{ type: "text", text: "new" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("root"),
        created_at: "2024-01-03T00:00:00Z",
      },
    ];

    act(() => {
      result.current.loadChatHistory(messages);
    });

    act(() => {
      result.current.setActiveMessageId(buildMessageId("missing-active-id"));
    });

    expect(result.current.messages.map((message) => message.id)).toEqual([
      buildMessageId(buildMessageId("root")),
      buildMessageId("leaf-new"),
    ]);
  });

  it("keeps a still-valid active branch when a refetch adds a sibling: stream-terminal-sibling-count-reload-parity", () => {
    const { result } = renderHook(() => useChatState());
    const initialMessages: ChatMessageResponse[] = [
      {
        id: buildMessageId("root"),
        role: "user",
        parts: [{ type: "text", text: buildMessageId("root") }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("leaf-old"),
        role: "assistant",
        parts: [{ type: "text", text: "old" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("root"),
        created_at: "2024-01-02T00:00:00Z",
      },
    ];
    const refetchedMessages: ChatMessageResponse[] = [
      ...initialMessages,
      {
        id: buildMessageId("leaf-new"),
        role: "assistant",
        parts: [{ type: "text", text: "new sibling" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("root"),
        created_at: "2024-01-03T00:00:00Z",
      },
    ];

    act(() => {
      result.current.loadChatHistory(initialMessages);
    });
    expect(result.current.activeMessageId).toBe(buildMessageId("leaf-old"));

    act(() => {
      result.current.loadChatHistory(refetchedMessages);
    });

    expect(result.current.activeMessageId).toBe(buildMessageId("leaf-old"));
    expect(result.current.messages.map((message) => message.id)).toEqual([
      buildMessageId(buildMessageId("root")),
      buildMessageId("leaf-old"),
    ]);
    expect(result.current.saveableMessages.map((message) => message.id)).toEqual([
      buildMessageId(buildMessageId("root")),
      buildMessageId("leaf-old"),
      buildMessageId("leaf-new"),
    ]);
    expect(result.current.chatTree.nodeMap.get(buildMessageId("root"))?.children).toHaveLength(2);
  });

  it("applies canonical parent changes to children, siblings, and active path in one history load", () => {
    const { result } = renderHook(() => useChatState());
    const initialMessages = [
      chatResponse(buildMessageId("root"), buildMessageId("root"), null, "2024-01-01T00:00:00Z"),
      chatResponse(buildMessageId("old-parent"), "old parent", buildMessageId("root"), "2024-01-01T00:00:01Z"),
      chatResponse(buildMessageId("new-parent"), "new parent", buildMessageId("root"), "2024-01-01T00:00:02Z"),
      chatResponse("moved", "moved", buildMessageId("old-parent"), "2024-01-01T00:00:03Z"),
    ];
    const canonicalMessages = [
      initialMessages[0],
      initialMessages[1],
      initialMessages[2],
      chatResponse("moved", "moved", buildMessageId("new-parent"), "2024-01-01T00:00:03Z"),
    ];

    act(() => {
      result.current.loadChatHistory(initialMessages, buildMessageId("moved"));
    });
    act(() => {
      result.current.loadChatHistory(canonicalMessages, buildMessageId("moved"));
    });

    expect(result.current.activeMessageId).toBe(buildMessageId("moved"));
    expect(result.current.messages.map((message) => message.id)).toEqual([
      buildMessageId(buildMessageId("root")),
      buildMessageId("new-parent"),
      buildMessageId("moved"),
    ]);
    expect(
      result.current.chatTree.nodeMap.get(buildMessageId("old-parent"))?.children.map((node) => node.message.id),
    ).toEqual([]);
    expect(
      result.current.chatTree.nodeMap.get(buildMessageId("new-parent"))?.children.map((node) => node.message.id),
    ).toEqual([buildMessageId("moved")]);
  });

  it("uses the settled graph as the only source for source delete and continuation replacement: assistant-edit-continue-terminal-settled-apply stream-terminal-hint-not-canonical-graph", () => {
    const { result } = renderHook(() => useChatState());
    const staleSourceMessages = [
      chatResponse(buildMessageId("root"), buildMessageId("root"), null, "2024-01-01T00:00:00Z"),
      chatResponse(buildMessageId("source"), "old assistant", buildMessageId("root"), "2024-01-01T00:00:01Z", {
        role: "assistant",
      }),
      chatResponse("old-child", "old child", buildMessageId("source"), "2024-01-01T00:00:02Z"),
    ];
    const settledMessages = [
      staleSourceMessages[0],
      chatResponse("replacement", "continued assistant", buildMessageId("root"), "2024-01-01T00:00:03Z", {
        role: "assistant",
        continuation_source_message_id: buildMessageId("source"),
        deleted_source_message_id: buildMessageId("source"),
      }),
      chatResponse("new-child", "new child", buildMessageId("replacement"), "2024-01-01T00:00:04Z"),
    ];

    act(() => {
      result.current.loadChatHistory(staleSourceMessages, buildMessageId("old-child"));
    });
    act(() => {
      result.current.loadChatHistory(settledMessages, buildMessageId("new-child"));
    });

    expect(result.current.activeMessageId).toBe(buildMessageId("new-child"));
    expect(result.current.messages.map((message) => message.id)).toEqual([
      buildMessageId(buildMessageId("root")),
      buildMessageId("replacement"),
      buildMessageId("new-child"),
    ]);
    expect(result.current.saveableMessages.map((message) => message.id)).toEqual([
      buildMessageId(buildMessageId("root")),
      buildMessageId("replacement"),
      buildMessageId("new-child"),
    ]);
    expect(result.current.chatTree.nodeMap.has(buildMessageId("source"))).toBe(false);
    expect(
      result.current.chatTree.nodeMap.get(buildMessageId("root"))?.children.map((node) => node.message.id),
    ).toEqual([buildMessageId("replacement")]);
  });
});
