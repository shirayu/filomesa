import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import * as messageTree from "@/features/chat/messages/tree";
import {
  closeSessionMutationGate,
  resetChatSaveCoordinatorForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import type { Message } from "@/types/chat";
import { useChatMessageActions } from "./useChatMessageActions";
import { failedStreamState, makeMessage, setupUseChatMessageActionsTest } from "./useChatMessageActions.testUtils";

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
  },
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: vi.fn(),
  }),
}));
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));
vi.mock("@/features/chat/messages/tree", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/chat/messages/tree")>()),
}));

describe("useChatMessageActions regenerateAssistantMessage", () => {
  let testState: ReturnType<typeof setupUseChatMessageActionsTest>;

  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
    testState = setupUseChatMessageActionsTest();
  });

  it("does not add a regenerated message when a rendered handler runs after the session gate closes", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    const regenerateAssistantMessage = result.current.regenerateAssistantMessage;
    act(() => closeSessionMutationGate(mockDeps.currentSessionId!));

    await expect(regenerateAssistantMessage(testMessageId("assistant-1"))).resolves.toEqual({
      status: "noop",
      notify: false,
    });

    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
    expect(mockDeps.executeAssistantStream).not.toHaveBeenCalled();
  });

  it("should regenerate assistant message", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.regenerateAssistantMessage(testMessageId("assistant-1"))).resolves.toMatchObject({
      status: "saved",
    });
    expect(mockCallbacks.addMessage).toHaveBeenCalled();
    expect(mockDeps.executeAssistantStream).toHaveBeenCalled();
  });

  it("should not regenerate when loading", async () => {
    const { mockCallbacks, mockDeps } = testState;
    mockDeps.isLoading = true;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.regenerateAssistantMessage(testMessageId("assistant-1"))).resolves.toEqual({
      status: "noop",
      notify: true,
      reason: "busy",
    });
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
    expect(mockDeps.executeAssistantStream).not.toHaveBeenCalled();
  });

  it("should not regenerate non-assistant message", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.regenerateAssistantMessage(testMessageId("user-1"))).resolves.toEqual({
      status: "noop",
      notify: true,
      reason: "regenerate-target-not-assistant",
    });
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
    expect(mockDeps.executeAssistantStream).not.toHaveBeenCalled();
  });

  it("should send correct payload when regenerating assistant message", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.regenerateAssistantMessage(testMessageId("assistant-1"));
    expect(mockDeps.buildRequestMessages).toHaveBeenCalled();
    const buildCall = vi.mocked(mockDeps.buildRequestMessages).mock.calls[0];
    const historyMessages = buildCall[0];
    const parentMessage = buildCall[1];
    expect(historyMessages).toEqual([]);
    expect(parentMessage.id).toBe(testMessageId("user-1"));
    expect(extractDisplayText(parentMessage)).toBe("Hello");
    expect(parentMessage.role).toBe("user");
  });

  it("returns failed when regenerate stream reports a terminal failure without rejecting", async () => {
    const { mockCallbacks, mockDeps } = testState;
    vi.mocked(mockDeps.executeAssistantStream).mockResolvedValueOnce(failedStreamState);
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    await expect(result.current.regenerateAssistantMessage(testMessageId("assistant-1"))).resolves.toMatchObject({
      status: "failed",
    });
  });

  it("should send correct payload when regenerating in middle of conversation", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const treeBuilder = new ChatTreeBuilder();
    treeBuilder.addRoot({ id: "msg-1", role: "user", text: "A", created_at: "2024-01-01T00:00:00Z" });
    treeBuilder.addChild("msg-1", {
      id: "msg-2",
      role: "assistant",
      text: "B",
      created_at: "2024-01-01T00:00:01Z",
    });
    treeBuilder.addChild("msg-2", {
      id: "msg-3",
      role: "user",
      text: "C",
      created_at: "2024-01-01T00:00:02Z",
    });
    treeBuilder.addChild("msg-3", {
      id: "msg-4",
      role: "assistant",
      text: "D",
      created_at: "2024-01-01T00:00:03Z",
    });
    const extendedMessages: Message[] = [
      makeMessage("msg-1", "user", "A", null, 0),
      makeMessage("msg-2", "assistant", "B", "msg-1", 1),
      makeMessage("msg-3", "user", "C", "msg-2", 2),
      makeMessage("msg-4", "assistant", "D", "msg-3", 3),
    ];
    mockDeps.chatTree = treeBuilder.build();
    mockDeps.messages = extendedMessages;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.regenerateAssistantMessage(testMessageId("msg-4"));
    expect(mockDeps.buildRequestMessages).toHaveBeenCalled();
    const buildCall = vi.mocked(mockDeps.buildRequestMessages).mock.calls[0];
    const historyMessages = buildCall[0];
    const parentMessage = buildCall[1];
    expect(historyMessages).toHaveLength(2);
    expect(historyMessages[0].id).toBe(testMessageId("msg-1"));
    expect(extractDisplayText(historyMessages[0])).toBe("A");
    expect(historyMessages[1].id).toBe(testMessageId("msg-2"));
    expect(extractDisplayText(historyMessages[1])).toBe("B");
    expect(parentMessage.id).toBe(testMessageId("msg-3"));
    expect(extractDisplayText(parentMessage)).toBe("C");
    expect(parentMessage.role).toBe("user");
  });

  it("should not regenerate when assistant has no parent", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const treeBuilder = new ChatTreeBuilder();
    treeBuilder.addRoot({
      id: "assistant-root",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      created_at: "2024-01-01T00:00:00Z",
    });
    mockDeps.chatTree = treeBuilder.build();
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.regenerateAssistantMessage(testMessageId("assistant-root"))).resolves.toEqual({
      status: "noop",
      notify: true,
      reason: "regenerate-no-parent",
    });
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
  });

  it("should not regenerate when parent is not a user message", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const treeBuilder = new ChatTreeBuilder();
    treeBuilder.addRoot({
      id: "assist-1",
      role: "assistant",
      text: "A",
      created_at: "2024-01-01T00:00:00Z",
    });
    treeBuilder.addChild("assist-1", {
      id: "assist-2",
      role: "assistant",
      parts: [{ type: "text", text: "B" }],
      created_at: "2024-01-01T00:00:01Z",
    });
    mockDeps.chatTree = treeBuilder.build();
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.regenerateAssistantMessage(testMessageId("assist-2"))).resolves.toEqual({
      status: "noop",
      notify: true,
      reason: "regenerate-parent-not-user",
    });
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
  });

  it("notifies with a distinct reason when the branch to the parent resolves empty", async () => {
    const { mockCallbacks, mockDeps } = testState;
    vi.spyOn(messageTree, "collectAncestorMessages").mockReturnValueOnce([]);
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.regenerateAssistantMessage(testMessageId("assistant-1"))).resolves.toEqual({
      status: "noop",
      notify: true,
      reason: "regenerate-empty-branch",
    });
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
  });
});
