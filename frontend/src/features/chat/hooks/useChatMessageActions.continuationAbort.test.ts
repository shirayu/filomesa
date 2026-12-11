import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import {
  type MessageActionCallbacks,
  type MessageActionDependencies,
  useChatMessageActions,
} from "./useChatMessageActions";

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: vi.fn() }),
}));
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const createHarness = () => {
  const tree = new ChatTreeBuilder();
  tree.addRoot({ id: "user-1", role: "user", text: "Question", created_at: "2024-01-01T00:00:00Z" });
  tree.addChild("user-1", {
    id: "assistant-1",
    role: "assistant",
    text: "Answer",
    created_at: "2024-01-01T00:00:01Z",
  });
  const callbacks: MessageActionCallbacks = {
    addMessage: vi.fn(),
    removeMessage: vi.fn(),
    clearAssistantEditContinuationProjection: vi.fn(),
    updateMessageId: vi.fn(),
    applyCanonicalMessage: vi.fn(),
    setActiveMessageId: vi.fn(),
    setResendingMessageId: vi.fn(),
    setMessageOperationState: vi.fn(),
  };
  const messages: Message[] = [];
  const deps: MessageActionDependencies = {
    chatTree: tree.build(),
    messages,
    isLoading: false,
    isTempMode: false,
    hasUserMessageSubmittedAutomation: false,
    currentSessionId: buildSessionId("session-1"),
    getCurrentBoundaryKey: () => createSessionChatBoundaryKey(buildSessionId("session-1")),
    chatPromptConfig: null,
    executeAssistantStream: vi.fn(),
    buildRequestMessages: vi.fn((history: Message[], current: Message) => [...history, current]),
    deleteMessage: vi.fn(),
    triggerUserMessageSubmitted: vi.fn(),
  };
  return { callbacks, deps };
};

describe("useChatMessageActions continuation abort", () => {
  it("does not start an already aborted command", async () => {
    const { callbacks, deps } = createHarness();
    const controller = new AbortController();
    controller.abort();
    const { result } = renderHook(() => useChatMessageActions(callbacks, deps));
    await result.current.continueAssistantMessage({
      messageId: testMessageId("assistant-1"),
      signal: controller.signal,
    });
    expect(callbacks.addMessage).not.toHaveBeenCalled();
    expect(deps.executeAssistantStream).not.toHaveBeenCalled();
  });

  it("removes only its temporary message when aborted", async () => {
    const { callbacks, deps } = createHarness();
    const controller = new AbortController();
    vi.mocked(deps.executeAssistantStream).mockImplementation(
      () =>
        new Promise((resolve) =>
          controller.signal.addEventListener(
            "abort",
            () =>
              resolve({
                finalContent: "",
                finalReasoning: "",
                streamStatus: "aborted",
                streamErrorMessage: null,
                assistantMessagePayload: null,
              }),
            { once: true },
          ),
        ),
    );
    const { result } = renderHook(() => useChatMessageActions(callbacks, deps));
    const pending = result.current.continueAssistantMessage({
      messageId: testMessageId("assistant-1"),
      deleteSourceAfterContinue: true,
      signal: controller.signal,
    });
    controller.abort();
    await pending;
    const temporaryMessageId = vi.mocked(callbacks.addMessage).mock.calls[0]?.[0].id;
    expect(callbacks.removeMessage).toHaveBeenCalledWith(temporaryMessageId);
    expect(callbacks.removeMessage).not.toHaveBeenCalledWith(testMessageId("assistant-1"));
    expect(deps.deleteMessage).not.toHaveBeenCalled();
  });

  it("clears assistant edit continuation projection when the temporary continuation is visible", async () => {
    const { callbacks, deps } = createHarness();
    const projectionToken = Symbol("projection");
    const { result } = renderHook(() => useChatMessageActions(callbacks, deps));

    await result.current.continueAssistantMessage({
      messageId: testMessageId("assistant-1"),
      signal: new AbortController().signal,
      assistantEditContinuationProjectionToken: projectionToken,
    });

    expect(callbacks.addMessage).toHaveBeenCalledOnce();
    expect(callbacks.clearAssistantEditContinuationProjection).toHaveBeenCalledWith(projectionToken);
  });
});
