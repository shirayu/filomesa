import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import {
  CHAT_BOUNDARY_KEYS,
  type ChatBoundaryKey,
  createSessionChatBoundaryKey,
} from "@/features/chat/shared/chatBoundaryKey";

import { ChatTreeBuilder } from "@/features/chat/test-utils";
import {
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildSessionId,
  buildSessionRevision,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { ImagePart, SaveChatSessionResponse, TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableInputAudioPart } from "@/types/chat";
import { USER_MESSAGE_SUBMITTED_SOURCE_KIND } from "@/types/workflow/contracts.gen";
import {
  type MessageActionCallbacks,
  type MessageActionDependencies,
  useChatMessageActions,
} from "./useChatMessageActions";
import { makeMessage } from "./useChatMessageEditMessage.testUtils";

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

const NO_ATTACHMENTS: {
  imageParts: ImagePart[];
  audioParts: RenderableInputAudioPart[];
  textAttachmentParts: TextAttachmentPart[];
} = {
  imageParts: [],
  audioParts: [],
  textAttachmentParts: [],
};

describe("useChatMessageActions - editMessage", () => {
  let mockCallbacks: MessageActionCallbacks;
  let mockDeps: MessageActionDependencies;

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(chatSessionService.saveSession).mockResolvedValue(undefined);
    mockCallbacks = {
      addMessage: vi.fn(),
      removeMessage: vi.fn(),
      updateMessageId: vi.fn(),
      applyCanonicalMessage: vi.fn(),
      setActiveMessageId: vi.fn(),
      setResendingMessageId: vi.fn(),
      setMessageOperationState: vi.fn(),
    };
    const treeBuilder = new ChatTreeBuilder();
    treeBuilder.addRoot({ id: "user-1", role: "user", text: "Hello", created_at: "2024-01-01T00:00:00Z" });
    treeBuilder.addChild("user-1", {
      id: "assistant-1",
      role: "assistant",
      text: "Hi",
      created_at: "2024-01-01T00:00:01Z",
    });
    mockDeps = {
      chatTree: treeBuilder.build(),
      messages: [
        makeMessage("user-1", "user", "Hello", null, 0),
        makeMessage("assistant-1", "assistant", "Hi", "user-1", 1),
      ],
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
      onSessionSaved: vi.fn(),
    };
  });

  describe("editMessage", () => {
    it("should return message id if content unchanged", async () => {
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
      const message = mockDeps.messages[0];
      const resultId = await result.current.editMessage({
        source: message,
        textContent: extractDisplayText(message),
        ...NO_ATTACHMENTS,
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
      expect(resultId).toEqual({ status: "unchanged" });
      expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
    });
    it("should create sibling message with new content", async () => {
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
      const message = mockDeps.messages[0];
      await result.current.editMessage({
        source: message,
        textContent: "New content",
        ...NO_ATTACHMENTS,
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
      expect(mockCallbacks.addMessage).toHaveBeenCalled();
      expect(mockCallbacks.setActiveMessageId).toHaveBeenCalled();
    });
    it("copies active descendants into the same save batch when requested", async () => {
      vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => ({
        session: {
          id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          title: null,
          created_at: "2024-01-01T00:00:00Z",
          last_activity: "2024-01-01T00:00:00Z",
          revision: buildSessionRevision(1),
        },
        saved_message_count: messages.length,
        saved_messages: messages,
      }));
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
      expect(addedMessages).toHaveLength(2);
      const [sibling, copiedDescendant] = addedMessages;
      expect(copiedDescendant).toMatchObject({
        role: "assistant",
        parent_chat_message_id: sibling?.id,
        parts: [{ type: "text", text: "Hi" }],
        edited_source_message_id: null,
        continuation_source_message_id: null,
      });
      expect(copiedDescendant?.id).not.toBe(mockDeps.messages[1]?.id);
      expect(chatSessionService.saveSession).toHaveBeenCalledWith(
        expect.arrayContaining([sibling, copiedDescendant]),
        buildSessionId("session-1"),
      );
      expect(mockCallbacks.setActiveMessageId).toHaveBeenLastCalledWith(copiedDescendant?.id);
    });
    it("should trigger response when requested", async () => {
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
      const message = mockDeps.messages[0];
      await result.current.editMessage({
        source: message,
        textContent: "New content",
        ...NO_ATTACHMENTS,
        action: "save-and-submit",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
      expect(mockDeps.executeAssistantStream).toHaveBeenCalled();
      expect(mockDeps.onSessionSaved).not.toHaveBeenCalled();
    });
    it("sends no prior history when editing the root message, even if an older root branch exists", async () => {
      // Regression test: a second, newer root branch existed in the tree (e.g. left over
      // from a previous edit of the root message). Editing the original root message must
      // not leak that unrelated branch's messages into the request history.
      const treeBuilder = new ChatTreeBuilder();
      treeBuilder.addRoot({ id: "user-1", role: "user", text: "Hello", created_at: "2024-01-01T00:00:00Z" });
      treeBuilder.addChild("user-1", {
        id: "assistant-1",
        role: "assistant",
        text: "Hi",
        created_at: "2024-01-01T00:00:01Z",
      });
      treeBuilder.addRoot({
        id: "user-unrelated",
        role: "user",
        text: "Unrelated newer root",
        created_at: "2024-01-01T00:00:02Z",
      });
      treeBuilder.addChild("user-unrelated", {
        id: "assistant-unrelated",
        role: "assistant",
        text: "Unrelated newer answer",
        created_at: "2024-01-01T00:00:03Z",
      });
      mockDeps.chatTree = treeBuilder.build();

      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
      const message = mockDeps.messages[0];
      await result.current.editMessage({
        source: message,
        textContent: "New content",
        ...NO_ATTACHMENTS,
        action: "save-and-submit",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });

      const buildRequestMessagesCalls = vi.mocked(mockDeps.buildRequestMessages).mock.calls;
      const [history] = buildRequestMessagesCalls[buildRequestMessagesCalls.length - 1]!;
      expect(history).toHaveLength(0);
    });
    it("triggers user-message-submitted automation with the message-edit source kind", async () => {
      mockDeps.hasUserMessageSubmittedAutomation = true;
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
      const message = mockDeps.messages[0];
      await result.current.editMessage({
        source: message,
        textContent: "New content",
        ...NO_ATTACHMENTS,
        action: "save-and-submit",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
      expect(mockDeps.triggerUserMessageSubmitted).toHaveBeenCalledWith(
        expect.objectContaining({ role: "user" }),
        expect.objectContaining({ kind: USER_MESSAGE_SUBMITTED_SOURCE_KIND.MESSAGE_EDIT }),
      );
    });
    it("applies canonical edited message when saved_messages order differs", async () => {
      vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => {
        const typedMessages = messages;
        const edited = typedMessages[typedMessages.length - 1]!;
        return {
          session: {
            id: buildSessionId("session-1"),
            user_id: buildUserId("user-1"),
            title: null,
            created_at: "2024-01-01T00:00:00Z",
            last_activity: "2024-01-01T00:00:00Z",
            revision: buildSessionRevision(1),
          },
          saved_message_count: typedMessages.length,
          saved_messages: [{ ...edited, id: buildMessageId("db-edited-id") }, typedMessages[0], typedMessages[1]],
        };
      });
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
      const originalMessage = mockDeps.messages[0]!;
      const resultId = await result.current.editMessage({
        source: originalMessage,
        textContent: "Edited content",
        ...NO_ATTACHMENTS,
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
      const editedMessage = vi.mocked(mockCallbacks.addMessage).mock.calls[0]?.[0];
      expect(editedMessage.id).toBeTruthy();
      expect(mockCallbacks.applyCanonicalMessage).toHaveBeenCalledWith(
        editedMessage.id,
        expect.objectContaining({ id: buildMessageId("db-edited-id") }),
      );
      expect(resultId).toHaveProperty("afterSave", expect.any(Function));
      if (resultId.status === "saved") resultId.afterSave?.();
      expect(mockDeps.onSessionSaved).toHaveBeenCalledWith(expect.objectContaining({ saved_message_count: 3 }));
      expect(resultId).toMatchObject({ status: "saved", messageId: buildMessageId("db-edited-id") });
    });
    it("applies canonical image parts returned by the saved session", async () => {
      const retained = {
        id: buildPartId("part-retained"),
        type: "image" as const,
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("old-asset"),
      };
      const pending = {
        id: buildPartId("part-pending"),
        type: "image" as const,
        media_type: "image/jpeg",
        media_asset_id: buildMediaAssetId("new-asset"),
      };
      vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => {
        const edited = messages.at(-1)!;
        return {
          session: {
            id: buildSessionId("session-1"),
            user_id: buildUserId("user-1"),
            title: null,
            created_at: "2024-01-01T00:00:00Z",
            last_activity: "2024-01-01T00:00:00Z",
            revision: buildSessionRevision(1),
          },
          saved_message_count: messages.length,
          saved_messages: [
            ...messages.slice(0, -1),
            {
              ...edited,
              id: buildMessageId("db-image-edit"),
              parts: [
                { type: "text", text: "with images" },
                { ...retained, media_asset_id: buildMediaAssetId("copied-asset") },
                { ...pending, media_asset_id: buildMediaAssetId("moved-asset") },
              ],
            },
          ],
        };
      });
      const source = { ...mockDeps.messages[0]!, parts: [{ type: "text" as const, text: "Hello" }, retained] };
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

      await result.current.editMessage({
        source,
        textContent: "with images",
        imageParts: [retained, pending],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });

      expect(mockCallbacks.applyCanonicalMessage).toHaveBeenCalledWith(
        expect.any(String),
        expect.objectContaining({
          id: buildMessageId("db-image-edit"),
          parts: [
            { type: "text", text: "with images" },
            expect.objectContaining({ media_asset_id: buildMediaAssetId("copied-asset") }),
            expect.objectContaining({ media_asset_id: buildMediaAssetId("moved-asset") }),
          ],
        }),
      );
    });

    it("does not save source generation metadata when editing an image message", async () => {
      const retained = {
        id: buildPartId("part-retained"),
        type: "image" as const,
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("old-asset"),
      };
      const source: Message = {
        ...mockDeps.messages[0]!,
        id: buildMessageId("user-with-image"),
        parts: [{ id: buildPartId("part-old-text"), type: "text" as const, text: "Hello" }, retained],
        generation_request: { model: "gpt-4.1" },
        generation_result: { finish_reason: "stop" },
        generation_telemetry: {
          started_at: "2024-01-01T00:00:01Z",
          completed_at: "2024-01-01T00:00:02Z",
          part_telemetry: {
            "part-old-text": {
              source: "assistant",
              generated_started_at: "2024-01-01T00:00:01Z",
              generated_completed_at: "2024-01-01T00:00:02Z",
            },
          },
        },
      };
      vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => {
        const edited = messages.at(-1)!;
        expect(edited).toMatchObject({
          edited_source_message_id: buildMessageId("user-with-image"),
          generation_request: undefined,
          generation_result: undefined,
          generation_telemetry: undefined,
          parts: [{ type: "text", text: "with retained image" }, retained],
        });
        return {
          session: {
            id: buildSessionId("session-1"),
            user_id: buildUserId("user-1"),
            title: null,
            created_at: "2024-01-01T00:00:00Z",
            last_activity: "2024-01-01T00:00:00Z",
            revision: buildSessionRevision(1),
          },
          saved_message_count: messages.length,
          saved_messages: [
            ...messages.slice(0, -1),
            {
              ...edited,
              id: buildMessageId("db-image-edit"),
            },
          ],
        };
      });
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

      await result.current.editMessage({
        source,
        textContent: "with retained image",
        imageParts: [retained],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });

      expect(chatSessionService.saveSession).toHaveBeenCalled();
      expect(mockCallbacks.applyCanonicalMessage).toHaveBeenCalledWith(
        expect.any(String),
        expect.objectContaining({ id: buildMessageId("db-image-edit") }),
      );
    });
    it("does not apply a save response after the session boundary changes", async () => {
      let resolveSave: ((value: SaveChatSessionResponse | undefined) => void) | undefined;
      vi.mocked(chatSessionService.saveSession).mockReturnValue(
        new Promise<SaveChatSessionResponse | undefined>((resolve) => {
          resolveSave = resolve;
        }),
      );
      let boundaryKey: ChatBoundaryKey = createSessionChatBoundaryKey(buildSessionId("session-1"));
      mockDeps.getCurrentBoundaryKey = () => boundaryKey;
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
      const save = result.current.editMessage({
        source: mockDeps.messages[0]!,
        textContent: "changed",
        ...NO_ATTACHMENTS,
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });

      boundaryKey = createSessionChatBoundaryKey(buildSessionId("session-2"));
      resolveSave?.({
        session: {
          id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          title: null,
          created_at: "2024-01-01T00:00:00Z",
          last_activity: "2024-01-01T00:00:00Z",
          revision: buildSessionRevision(1),
        },
        saved_message_count: 1,
        saved_messages: [
          { ...mockDeps.messages[0]!, id: buildMessageId("db-stale"), parts: [{ type: "text", text: "changed" }] },
        ],
      });
      await expect(save).resolves.toMatchObject({ status: "failed", retryable: true });
      expect(mockCallbacks.applyCanonicalMessage).not.toHaveBeenCalled();
      expect(mockCallbacks.removeMessage).not.toHaveBeenCalled();
    });
  });

  describe("editMessage error handling", () => {
    it("should handle saveEditedMessage failure and return null", async () => {
      vi.mocked(chatSessionService.saveSession).mockRejectedValueOnce(new Error("save failed"));
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
      const message = mockDeps.messages[0]!;
      const resultId = await result.current.editMessage({
        source: message,
        textContent: "Changed content",
        ...NO_ATTACHMENTS,
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
      expect(resultId).toMatchObject({ status: "failed", retryable: true });
      expect(mockCallbacks.removeMessage).toHaveBeenCalled();
      expect(mockCallbacks.setActiveMessageId).toHaveBeenCalledWith(message.id);
    });
    it("should not call saveEditedMessage in temp mode", async () => {
      mockDeps.isTempMode = true;
      const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
      const message = mockDeps.messages[0]!;
      const resultId = await result.current.editMessage({
        source: message,
        textContent: "Changed content",
        ...NO_ATTACHMENTS,
        action: "save",
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
      });
      expect(chatSessionService.saveSession).not.toHaveBeenCalled();
      expect(resultId).toBeDefined();
    });
  });
});
