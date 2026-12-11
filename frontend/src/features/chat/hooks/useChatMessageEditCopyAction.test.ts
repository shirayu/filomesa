import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildChatTreeFromMessages } from "@/features/chat/messages/tree";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  buildMediaAssetId,
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { MessageActionCallbacks, MessageActionDependencies } from "./useChatMessageActions";
import { useChatMessageActions } from "./useChatMessageActions";
import { finishedStreamState, makeMessage, setupUseChatMessageActionsTest } from "./useChatMessageActions.testUtils";

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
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

const NO_ATTACHMENTS = {
  imageParts: [],
  audioParts: [],
  textAttachmentParts: [],
};

describe("useChatMessageActions - copied edit subtree", () => {
  let mockCallbacks: MessageActionCallbacks;
  let mockDeps: MessageActionDependencies;

  beforeEach(() => {
    ({ mockCallbacks, mockDeps } = setupUseChatMessageActionsTest());
  });

  it("copies only the active branch when sibling branches also exist", async () => {
    const activeBranch = [
      makeMessage("user-1", "user", "Hello", null, 0),
      makeMessage("assistant-active", "assistant", "Active answer", "user-1", 1),
      makeMessage("user-active", "user", "Active follow-up", "assistant-active", 2),
    ];
    const inactiveBranch = [
      makeMessage("assistant-inactive", "assistant", "Inactive answer", "user-1", 3),
      makeMessage("user-inactive", "user", "Inactive follow-up", "assistant-inactive", 4),
    ];
    mockDeps.messages = [...activeBranch, ...inactiveBranch];
    mockDeps.chatTree = buildChatTreeFromMessages(mockDeps.messages);
    mockDeps.activeMessageId = buildMessageId("user-active");
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    await result.current.editMessage({
      source: mockDeps.messages[0]!,
      textContent: "Edited root",
      ...NO_ATTACHMENTS,
      action: "save",
      keepDescendants: true,
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    const addedMessages = vi.mocked(mockCallbacks.addMessage).mock.calls.map(([message]) => message);
    expect(addedMessages).toHaveLength(3);
    expect(addedMessages.slice(1).map((message) => extractDisplayText(message))).toEqual([
      "Active answer",
      "Active follow-up",
    ]);
    expect(addedMessages.map((message) => message.id)).not.toContain(buildMessageId("assistant-inactive"));
    expect(addedMessages.map((message) => message.id)).not.toContain(buildMessageId("user-inactive"));
    expect(mockCallbacks.setActiveMessageId).toHaveBeenLastCalledWith(addedMessages.at(-1)?.id);
  });

  it("rejects save-and-submit for assistant messages with attachment changes", async () => {
    const source = {
      ...mockDeps.messages[1]!,
      parts: [
        { type: "text" as const, text: "Hi" },
        {
          type: "image" as const,
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("assistant-image"),
        },
      ],
    };
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    const resultId = await result.current.editMessage({
      source,
      textContent: "Edited answer",
      ...NO_ATTACHMENTS,
      action: "save-and-submit",
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    expect(resultId).toEqual({ status: "rejected", reason: "role" });
    expect(chatSessionService.saveSession).not.toHaveBeenCalled();
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
  });

  it("saves copied descendants before submitting the edited user message", async () => {
    mockDeps.executeAssistantStream = vi.fn().mockResolvedValue(null);
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    const outcome = await result.current.editMessage({
      source: mockDeps.messages[0]!,
      textContent: "Edited root",
      ...NO_ATTACHMENTS,
      action: "save-and-submit",
      keepDescendants: true,
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    const saveMessages = vi.mocked(chatSessionService.saveSession).mock.calls[0]?.[0] ?? [];
    expect(saveMessages).toHaveLength(mockDeps.messages.length + 2);
    expect(saveMessages.slice(-2).map((message) => extractDisplayText(message))).toEqual(["Edited root", "Hi"]);
    expect(mockDeps.executeAssistantStream).toHaveBeenCalledTimes(1);
    expect(outcome).toMatchObject({ status: "saved-and-submitted", saveStatus: "aborted" });
  });

  it("returns a saved-and-submitted result when the response stream persists", async () => {
    mockDeps.executeAssistantStream = vi
      .fn()
      .mockImplementation((...args: Parameters<MessageActionDependencies["executeAssistantStream"]>) =>
        Promise.resolve({
          ...finishedStreamState,
          persistenceEvidenceByStep: {
            ...finishedStreamState.persistenceEvidenceByStep,
            [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: {
              ...finishedStreamState.persistenceEvidenceByStep[PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST],
              message_id: args[1],
            },
          },
        }),
      );
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    const outcome = await result.current.editMessage({
      source: mockDeps.messages[0]!,
      textContent: "Submitted root",
      ...NO_ATTACHMENTS,
      action: "save-and-submit",
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    expect(outcome).toMatchObject({ status: "saved-and-submitted", saveStatus: "saved" });
    expect(mockDeps.executeAssistantStream).toHaveBeenCalledTimes(1);
  });

  it("reports a failed submit after the edit save succeeds", async () => {
    mockDeps.executeAssistantStream = vi.fn().mockRejectedValue(new Error("stream failed"));
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    const outcome = await result.current.editMessage({
      source: mockDeps.messages[0]!,
      textContent: "Submitted root",
      ...NO_ATTACHMENTS,
      action: "save-and-submit",
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    expect(outcome).toMatchObject({ status: "saved-and-submitted", saveStatus: "failed" });
    expect(mockDeps.executeAssistantStream).toHaveBeenCalledTimes(1);
  });

  it("rolls back the edited sibling and copied descendants in reverse order", async () => {
    vi.mocked(chatSessionService.saveSession).mockRejectedValueOnce(new Error("save failed"));
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    const resultId = await result.current.editMessage({
      source: mockDeps.messages[0]!,
      textContent: "Changed root",
      ...NO_ATTACHMENTS,
      action: "save",
      keepDescendants: true,
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    const addedMessages = vi.mocked(mockCallbacks.addMessage).mock.calls.map(([message]) => message);
    expect(addedMessages).toHaveLength(2);
    expect(resultId).toMatchObject({ status: "failed", retryable: true });
    expect(mockCallbacks.removeMessage).toHaveBeenNthCalledWith(1, addedMessages[1]?.id);
    expect(mockCallbacks.removeMessage).toHaveBeenNthCalledWith(2, addedMessages[0]?.id);
    expect(mockCallbacks.setActiveMessageId).toHaveBeenLastCalledWith(mockDeps.messages[0]?.id);
  });

  it("rolls back and reports an invalid canonical response for a copied batch", async () => {
    vi.mocked(chatSessionService.saveSession).mockResolvedValueOnce({
      session: {
        id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        title: null,
        created_at: "2024-01-01T00:00:00Z",
        last_activity: "2024-01-01T00:00:00Z",
        revision: buildSessionRevision(1),
      },
      saved_message_count: 0,
      saved_messages: [],
    });
    mockDeps.onInvalidCanonicalResponse = vi.fn();
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    const resultId = await result.current.editMessage({
      source: mockDeps.messages[0]!,
      textContent: "Changed root",
      ...NO_ATTACHMENTS,
      action: "save",
      keepDescendants: true,
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    expect(resultId).toMatchObject({ status: "failed", retryable: true });
    expect(mockDeps.onInvalidCanonicalResponse).toHaveBeenCalledTimes(1);
    expect(mockCallbacks.removeMessage).toHaveBeenCalledTimes(2);
    expect(mockCallbacks.setActiveMessageId).toHaveBeenLastCalledWith(mockDeps.messages[0]?.id);
  });
});
