import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatTree, ChatTreeNode, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
import {
  applyChatPageStateOverrides,
  type ChatPageStateOverrides,
  createChatPageStateFixture,
} from "./__tests__/chatPageStateFixture";
import { useChatPageHandlers } from "./useChatPageHandlers";

const mockDeleteChatMessage = vi.fn();
const mockDeleteChatBranch = vi.fn();
const mockPublishChatSessionChanged = vi.fn();
vi.mock("@/types/api/sdk.gen", () => ({
  deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete: (...args: unknown[]) => mockDeleteChatMessage(...args),
  deleteChatBranchApiSessionsSessionIdMessagesBranchesDelete: (...args: unknown[]) => mockDeleteChatBranch(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

vi.mock("@/features/chat/sessions/chatSessionEvents", () => ({
  publishChatSessionChanged: (...args: unknown[]) => mockPublishChatSessionChanged(...args),
  publishChatSessionDeleted: vi.fn(),
}));

type ChatPageState = Parameters<typeof useChatPageHandlers>[0];

const createMessage = (
  overrides: Partial<Message> & { id: string; role: Message["role"]; content?: string },
): Message => {
  const textContent = overrides.content;
  return {
    session_id: buildSessionId("session-1"),
    user_id: buildUserId("user-1"),
    parent_chat_message_id: null,
    created_at: "2024-01-01T00:00:00Z",
    parts: overrides.parts ?? [{ type: "text", text: textContent }],
    ...overrides,
  };
};

const createState = (overrides: ChatPageStateOverrides = {}): ChatPageState => {
  const state = createChatPageStateFixture();
  vi.spyOn(state.helpers.queryClient, "invalidateQueries");
  return applyChatPageStateOverrides(state, overrides);
};

describe("useChatPageHandlers deletion flows", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
  });

  it("removes locally when deleting in temp mode", async () => {
    const state = createState({
      session: { isTempMode: true, currentSessionId: undefined },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleDeleteMessage(buildMessageId("msg-1"));
    });

    expect(state.chat.actions.removeMessage).toHaveBeenCalledWith(buildMessageId("msg-1"));
    expect(state.helpers.handleSuccess).toHaveBeenCalledWith("chat.delete.success");
    expect(mockDeleteChatMessage).not.toHaveBeenCalled();
  });

  it("deletes via API and updates cache for persisted sessions", async () => {
    const parentMessage = createMessage({ id: buildMessageId("parent-1"), role: "user", content: "parent" });
    const message = createMessage({
      id: buildMessageId("msg-1"),
      role: "assistant",
      parts: [{ type: "text", text: "hello" }],
      parent_chat_message_id: buildMessageId("parent-1"),
    });
    const parentNode: ChatTreeNode = { message: parentMessage, children: [] };
    const messageNode: ChatTreeNode = { message, children: [] };
    parentNode.children = [messageNode];
    const chatTree: ChatTree = {
      roots: [parentNode],
      nodeMap: new Map([
        [buildMessageId("parent-1"), parentNode],
        [buildMessageId("msg-1"), messageNode],
      ]),
    };
    const pendingRef: { current: MessageId | null | undefined } = { current: undefined };
    const state = createState({
      session: {
        currentSessionId: buildSessionId("session-1"),
        isTempMode: false,
        pendingActiveMessageIdAfterDeleteRef: pendingRef,
      },
      chat: {
        data: { allMessages: [parentMessage, message], activeMessageId: buildMessageId("msg-1"), chatTree },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    mockDeleteChatMessage.mockResolvedValue({ data: { session_revision: 2 } });

    await act(async () => {
      await result.current.handleDeleteMessage(buildMessageId("msg-1"));
    });

    expect(mockDeleteChatMessage).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { session_id: buildSessionId("session-1"), message_id: buildMessageId("msg-1") },
      query: { expected_revision: 1 },
    });
    expect(state.helpers.queryClient.invalidateQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
    });
    expect(state.helpers.queryClient.invalidateQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.CHAT_SESSIONS,
    });
    expect(mockPublishChatSessionChanged).toHaveBeenCalledWith(buildSessionId("session-1"), "message-deleted");
    expect(state.helpers.handleSuccess).toHaveBeenCalledWith("chat.delete.success");
    expect(pendingRef.current).toBe(buildMessageId("parent-1"));
  });

  it("chooses the newest sibling leaf after deleting the active branch", async () => {
    const parentMessage = createMessage({ id: buildMessageId("parent-1"), role: "user", content: "parent" });
    const message = createMessage({
      id: buildMessageId("msg-1"),
      role: "assistant",
      parts: [{ type: "text", text: "delete me" }],
      parent_chat_message_id: buildMessageId("parent-1"),
      created_at: "2024-01-01T00:00:01Z",
    });
    const olderSibling = createMessage({
      id: buildMessageId("msg-2"),
      role: "assistant",
      parts: [{ type: "text", text: "older" }],
      parent_chat_message_id: buildMessageId("parent-1"),
      created_at: "2024-01-01T00:00:02Z",
    });
    const newerSibling = createMessage({
      id: buildMessageId("msg-3"),
      role: "assistant",
      parts: [{ type: "text", text: "newer" }],
      parent_chat_message_id: buildMessageId("parent-1"),
      created_at: "2024-01-01T00:00:03Z",
    });
    const newerLeaf = createMessage({
      id: buildMessageId("msg-4"),
      role: "user",
      parts: [{ type: "text", text: "newer child" }],
      parent_chat_message_id: buildMessageId("msg-3"),
      created_at: "2024-01-01T00:00:04Z",
    });
    const parentNode: ChatTreeNode = { message: parentMessage, children: [] };
    const messageNode: ChatTreeNode = { message, children: [] };
    const olderNode: ChatTreeNode = { message: olderSibling, children: [] };
    const newerNode: ChatTreeNode = { message: newerSibling, children: [] };
    const newerLeafNode: ChatTreeNode = { message: newerLeaf, children: [] };
    newerNode.children = [newerLeafNode];
    parentNode.children = [messageNode, olderNode, newerNode];
    const pendingRef: { current: MessageId | null | undefined } = { current: undefined };
    const state = createState({
      session: {
        currentSessionId: buildSessionId("session-1"),
        isTempMode: false,
        pendingActiveMessageIdAfterDeleteRef: pendingRef,
      },
      chat: {
        data: {
          allMessages: [parentMessage, message, olderSibling, newerSibling, newerLeaf],
          activeMessageId: buildMessageId("msg-1"),
          chatTree: {
            roots: [parentNode],
            nodeMap: new Map([
              [buildMessageId("parent-1"), parentNode],
              [buildMessageId("msg-1"), messageNode],
              [buildMessageId("msg-2"), olderNode],
              [buildMessageId("msg-3"), newerNode],
              [buildMessageId("msg-4"), newerLeafNode],
            ]),
          },
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));
    mockDeleteChatMessage.mockResolvedValue({ data: { session_revision: 2 } });

    await act(async () => {
      await result.current.handleDeleteMessage(buildMessageId("msg-1"));
    });

    expect(pendingRef.current).toBe(buildMessageId("msg-4"));
  });

  it("does not set pending active id when active id is not in the tree", async () => {
    const message = createMessage({ id: buildMessageId("msg-1"), role: "user", content: "hello" });
    const messageNode: ChatTreeNode = { message, children: [] };
    const pendingRef: { current: MessageId | null | undefined } = { current: undefined };
    const state = createState({
      session: {
        currentSessionId: buildSessionId("session-1"),
        isTempMode: false,
        pendingActiveMessageIdAfterDeleteRef: pendingRef,
      },
      chat: {
        data: {
          allMessages: [message],
          activeMessageId: buildMessageId("missing-active-id"),
          chatTree: { roots: [messageNode], nodeMap: new Map([[buildMessageId("msg-1"), messageNode]]) },
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));
    mockDeleteChatMessage.mockResolvedValue({ data: { session_revision: 2 } });

    await act(async () => {
      await result.current.handleDeleteMessage(buildMessageId("msg-1"));
    });

    expect(pendingRef.current).toBeUndefined();
  });

  it("removes branch and siblings locally in temp mode", async () => {
    const state = createState({
      session: { isTempMode: true, currentSessionId: undefined },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleDeleteMessageWithSiblings(buildMessageId("msg-1"));
    });

    expect(state.chat.actions.removeMessageWithSiblings).toHaveBeenCalledWith(buildMessageId("msg-1"));
    expect(state.helpers.handleSuccess).toHaveBeenCalledWith("chat.delete.success");
    expect(mockDeleteChatMessage).not.toHaveBeenCalled();
  });

  it("deletes all sibling branches and points the active id at the parent", async () => {
    const parentMessage = createMessage({ id: buildMessageId("parent-1"), role: "user", content: "parent" });
    const message = createMessage({
      id: buildMessageId("msg-1"),
      role: "assistant",
      parts: [{ type: "text", text: "first" }],
      parent_chat_message_id: buildMessageId("parent-1"),
      created_at: "2024-01-01T00:00:01Z",
    });
    const sibling = createMessage({
      id: buildMessageId("msg-2"),
      role: "assistant",
      parts: [{ type: "text", text: "second" }],
      parent_chat_message_id: buildMessageId("parent-1"),
      created_at: "2024-01-01T00:00:02Z",
    });
    const parentNode: ChatTreeNode = { message: parentMessage, children: [] };
    const messageNode: ChatTreeNode = { message, children: [] };
    const siblingNode: ChatTreeNode = { message: sibling, children: [] };
    parentNode.children = [messageNode, siblingNode];
    const chatTree: ChatTree = {
      roots: [parentNode],
      nodeMap: new Map([
        [buildMessageId("parent-1"), parentNode],
        [buildMessageId("msg-1"), messageNode],
        [buildMessageId("msg-2"), siblingNode],
      ]),
    };
    const pendingRef: { current: MessageId | null | undefined } = { current: undefined };
    const state = createState({
      session: {
        currentSessionId: buildSessionId("session-1"),
        isTempMode: false,
        pendingActiveMessageIdAfterDeleteRef: pendingRef,
      },
      chat: {
        data: {
          allMessages: [parentMessage, message, sibling],
          activeMessageId: buildMessageId("msg-1"),
          chatTree,
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    mockDeleteChatBranch.mockResolvedValue({ data: { session_revision: 2 } });

    await act(async () => {
      await result.current.handleDeleteMessageWithSiblings(buildMessageId("msg-1"));
    });

    expect(mockDeleteChatMessage).not.toHaveBeenCalled();
    expect(mockDeleteChatBranch).toHaveBeenCalledTimes(1);
    expect(mockDeleteChatBranch).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { session_id: buildSessionId("session-1") },
      body: { target_message_id: buildMessageId("msg-1"), expected_revision: 1 },
    });
    expect(mockPublishChatSessionChanged).toHaveBeenCalledWith(buildSessionId("session-1"), "message-deleted");
    expect(mockPublishChatSessionChanged).toHaveBeenCalledTimes(1);
    expect(pendingRef.current).toBe(buildMessageId("parent-1"));
    expect(state.helpers.handleSuccess).toHaveBeenCalledWith("chat.delete.success");
  });

  it("clears pending active id and reports errors when delete fails", async () => {
    const message = createMessage({ id: buildMessageId("msg-1"), role: "user", content: "hello" });
    const messageNode: ChatTreeNode = { message, children: [] };
    const pendingRef = {
      current: buildMessageId("stale"),
    };
    const state = createState({
      session: {
        currentSessionId: buildSessionId("session-1"),
        isTempMode: false,
        pendingActiveMessageIdAfterDeleteRef: pendingRef,
      },
      chat: {
        data: {
          allMessages: [message],
          activeMessageId: buildMessageId("msg-1"),
          chatTree: { roots: [messageNode], nodeMap: new Map([[buildMessageId("msg-1"), messageNode]]) },
        },
      },
    });
    const error = new Error("delete failed");
    mockDeleteChatMessage.mockRejectedValue(error);
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleDeleteMessage(buildMessageId("msg-1"));
    });

    expect(state.helpers.handleError).toHaveBeenCalledWith(error, "chat.delete.failed");
    expect(pendingRef.current).toBeUndefined();
    expect(state.helpers.handleSuccess).not.toHaveBeenCalled();
    expect(mockPublishChatSessionChanged).not.toHaveBeenCalled();
  });

  it("clears pending active id and reports errors when deleting siblings fails", async () => {
    const message = createMessage({ id: buildMessageId("msg-1"), role: "user", content: "hello" });
    const pendingRef = {
      current: buildMessageId("stale"),
    };
    const state = createState({
      session: {
        currentSessionId: buildSessionId("session-1"),
        isTempMode: false,
        pendingActiveMessageIdAfterDeleteRef: pendingRef,
      },
      chat: { data: { allMessages: [message] } },
    });
    const error = new Error("delete siblings failed");
    mockDeleteChatBranch.mockRejectedValue(error);
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleDeleteMessageWithSiblings(buildMessageId("msg-1"));
    });

    expect(state.helpers.handleError).toHaveBeenCalledWith(error, "chat.delete.failed");
    expect(pendingRef.current).toBeUndefined();
  });
});
