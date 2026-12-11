import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import {
  closeSessionMutationGate,
  resetChatSaveCoordinatorForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import type { MessageId } from "@/types/semantic-types.gen";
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

const command = (messageId: MessageId, editedContent?: string, deleteSourceAfterContinue = false) => ({
  messageId,
  editedContent,
  deleteSourceAfterContinue,
  signal: new AbortController().signal,
});

describe("useChatMessageActions continueAssistantMessage", () => {
  let testState: ReturnType<typeof setupUseChatMessageActionsTest>;

  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
    testState = setupUseChatMessageActionsTest();
  });

  it("does not add a continuation when a rendered handler runs after the session gate closes", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    const continueAssistantMessage = result.current.continueAssistantMessage;
    act(() => closeSessionMutationGate(mockDeps.currentSessionId!));

    await expect(continueAssistantMessage(command(testMessageId("assistant-1")))).resolves.toEqual({
      status: "noop",
      notify: false,
    });

    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
    expect(mockDeps.executeAssistantStream).not.toHaveBeenCalled();
  });

  it("should continue assistant message", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    const continueCommand = command(testMessageId("assistant-1"));
    await expect(result.current.continueAssistantMessage(continueCommand)).resolves.toMatchObject({
      status: "saved",
    });
    expect(mockCallbacks.addMessage).toHaveBeenCalled();
    expect(mockDeps.executeAssistantStream).toHaveBeenCalled();
    expect(vi.mocked(mockDeps.executeAssistantStream).mock.calls[0]?.[7]).toBe(continueCommand.signal);
  });

  it("should continue with edited content", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.continueAssistantMessage(command(testMessageId("assistant-1"), "Edited content"));
    expect(mockCallbacks.addMessage).toHaveBeenCalled();
    const addedMessage = vi.mocked(mockCallbacks.addMessage).mock.calls[0][0];
    expect(extractDisplayText(addedMessage)).toBe("Edited content");
  });

  it("should remove message on error", async () => {
    const { mockCallbacks, mockDeps } = testState;
    vi.mocked(mockDeps.executeAssistantStream).mockRejectedValue(new Error("Stream error"));
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.continueAssistantMessage(command(testMessageId("assistant-1")))).rejects.toThrow();
    expect(mockCallbacks.removeMessage).toHaveBeenCalled();
  });

  it("returns failed when continuation stream reports a terminal failure without rejecting", async () => {
    const { mockCallbacks, mockDeps } = testState;
    vi.mocked(mockDeps.executeAssistantStream).mockResolvedValueOnce(failedStreamState);
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    await expect(result.current.continueAssistantMessage(command(testMessageId("assistant-1")))).resolves.toMatchObject(
      {
        status: "failed",
      },
    );
    expect(mockCallbacks.removeMessage).not.toHaveBeenCalled();
  });

  it("passes source deletion intent to the continuation stream owner", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.continueAssistantMessage(command(testMessageId("assistant-1"), undefined, true));
    expect(mockCallbacks.addMessage).toHaveBeenCalled();
    expect(mockDeps.executeAssistantStream).toHaveBeenCalled();
    expect(mockDeps.deleteMessage).not.toHaveBeenCalled();
    expect(vi.mocked(mockDeps.executeAssistantStream).mock.calls[0]?.[8]).toEqual({
      editedContent: null,
      deleteSourceAfterContinue: true,
    });
  });

  it("regression: saved-session continuation must not stream a source-id trailing assistant as the DB payload", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.continueAssistantMessage(command(testMessageId("assistant-1"), "Edited content"));
    const addedMessage = vi.mocked(mockCallbacks.addMessage).mock.calls[0][0];
    const requestBuilder = vi.mocked(mockDeps.executeAssistantStream).mock.calls[0][6];
    if (!requestBuilder) throw new Error("Expected continuation request builder");

    expect(requestBuilder.providerOnlyTrailingMessages?.[0]?.id).toBe(addedMessage.id);
  });

  it("regression: saved-session source deletion must be handled by the continuation stream owner", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.continueAssistantMessage(command(testMessageId("assistant-1"), undefined, true));

    expect(mockDeps.deleteMessage).not.toHaveBeenCalled();
  });

  it("passes edited content to the continuation stream owner", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.continueAssistantMessage(command(testMessageId("assistant-1"), "Edited content"));

    expect(vi.mocked(mockDeps.executeAssistantStream).mock.calls[0]?.[8]).toEqual({
      editedContent: "Edited content",
      deleteSourceAfterContinue: false,
    });
  });

  it("should not delete source message when in temp mode", async () => {
    const { mockCallbacks, mockDeps } = testState;
    mockDeps.isTempMode = true;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.continueAssistantMessage(command(testMessageId("assistant-1"), undefined, true));
    expect(mockCallbacks.addMessage).toHaveBeenCalled();
    expect(mockDeps.executeAssistantStream).toHaveBeenCalled();
    expect(mockDeps.deleteMessage).not.toHaveBeenCalled();
    expect(mockCallbacks.removeMessage).toHaveBeenCalledTimes(0);
  });

  it("sets continuation_source_message_id on the new assistant message", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.continueAssistantMessage(command(testMessageId("assistant-1")));
    const addedMessage = vi.mocked(mockCallbacks.addMessage).mock.calls[0][0];
    expect(addedMessage.continuation_source_message_id).toBe(testMessageId("assistant-1"));
  });

  it("can continue from a freshly saved assistant edit before the chat tree observes it", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.continueAssistantMessage({
      messageId: testMessageId("assistant-edited"),
      sourceMessage: makeMessage("assistant-edited", "assistant", "Edited content", "user-1", 2),
      signal: new AbortController().signal,
    });

    expect(mockCallbacks.addMessage).toHaveBeenCalled();
    const addedMessage = vi.mocked(mockCallbacks.addMessage).mock.calls[0][0];
    expect(extractDisplayText(addedMessage)).toBe("Edited content");
    expect(addedMessage.continuation_source_message_id).toBe(testMessageId("assistant-edited"));
    expect(vi.mocked(mockDeps.executeAssistantStream).mock.calls[0]?.[4]).toBe(testMessageId("assistant-edited"));
    expect(vi.mocked(mockDeps.executeAssistantStream).mock.calls[0]?.[8]).toEqual({
      editedContent: null,
      deleteSourceAfterContinue: false,
    });
  });

  it("should not continue when loading", async () => {
    const { mockCallbacks, mockDeps } = testState;
    mockDeps.isLoading = true;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.continueAssistantMessage(command(testMessageId("assistant-1")))).resolves.toEqual({
      status: "noop",
      notify: true,
      reason: "busy",
    });
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
  });

  it("should not continue non-assistant message", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.continueAssistantMessage(command(testMessageId("user-1")))).resolves.toEqual({
      status: "noop",
      notify: true,
      reason: "continue-prepare-failed",
    });
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
  });

  it("should not continue assistant with no parent", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const treeBuilder = new ChatTreeBuilder();
    treeBuilder.addRoot({
      id: "assist-root",
      role: "assistant",
      text: "A",
      created_at: "2024-01-01T00:00:00Z",
    });
    mockDeps.chatTree = treeBuilder.build();
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.continueAssistantMessage(command(testMessageId("assist-root")))).resolves.toEqual({
      status: "noop",
      notify: true,
      reason: "continue-prepare-failed",
    });
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
  });
});
