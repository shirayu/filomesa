import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import {
  closeSessionMutationGate,
  resetChatSaveCoordinatorForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";

import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { ChatTreeBuilder } from "@/features/chat/test-utils";
import {
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildSessionId,
  buildSessionRevision,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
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

describe("useChatMessageActions - editMessage audio attachments", () => {
  let mockCallbacks: MessageActionCallbacks;
  let mockDeps: MessageActionDependencies;

  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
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

  it("rejects a stale edit handler after the session gate closes without creating an optimistic sibling", async () => {
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    const editMessage = result.current.editMessage;
    act(() => closeSessionMutationGate(mockDeps.currentSessionId!));

    await expect(
      editMessage({
        source: mockDeps.messages[0]!,
        textContent: "Preserved draft",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      }),
    ).resolves.toEqual({ status: "rejected", reason: "mutation-unavailable" });

    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
    expect(mockCallbacks.setActiveMessageId).not.toHaveBeenCalled();
    expect(chatSessionService.saveSession).not.toHaveBeenCalled();
  });

  it("treats an audio-only attachment change as a change, not unchanged (audio diff detection)", async () => {
    const audioPart = {
      id: buildPartId("part-audio-source"),
      type: "input_audio" as const,
      media_type: "audio/mpeg",
      media_asset_id: buildMediaAssetId("audio-asset-source"),
      format: "mp3",
    };
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    const message = { ...mockDeps.messages[0]!, parts: [{ type: "text" as const, text: "Hello" }, audioPart] };

    const resultRemoved = await result.current.editMessage({
      source: message,
      textContent: extractDisplayText(message),
      imageParts: [],
      audioParts: [],
      textAttachmentParts: [],
      action: "save",
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    expect(resultRemoved).not.toEqual({ status: "unchanged" });
    expect(mockCallbacks.addMessage).toHaveBeenCalled();
  });

  it("rejects an edit command that exceeds the audio attachment limit before saving", async () => {
    const audioParts = [
      {
        id: buildPartId("part-audio-limit-1"),
        type: "input_audio" as const,
        media_type: "audio/mpeg",
        media_asset_id: buildMediaAssetId("audio-asset-limit-1"),
        format: "mp3",
      },
      {
        id: buildPartId("part-audio-limit-2"),
        type: "input_audio" as const,
        media_type: "audio/mpeg",
        media_asset_id: buildMediaAssetId("audio-asset-limit-2"),
        format: "mp3",
      },
    ];
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    const editResult = await result.current.editMessage({
      source: mockDeps.messages[0]!,
      textContent: "edited with too many audio attachments",
      imageParts: [],
      audioParts,
      textAttachmentParts: [],
      action: "save",
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    expect(editResult).toEqual({ status: "rejected", reason: "invalid" });
    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
    expect(chatSessionService.saveSession).not.toHaveBeenCalled();
  });

  it("carries an edited message's audio attachment through to the saved sibling (edit-time audio loss regression)", async () => {
    const retainedAudio = {
      id: buildPartId("part-audio-retained"),
      type: "input_audio" as const,
      media_type: "audio/mpeg",
      media_asset_id: buildMediaAssetId("audio-asset"),
      format: "mp3",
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
            id: buildMessageId("db-audio-edit"),
          },
        ],
      };
    });
    const source = {
      ...mockDeps.messages[0]!,
      parts: [{ type: "text" as const, text: "Hello" }, retainedAudio],
    };
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    await result.current.editMessage({
      source,
      textContent: "edited with audio kept",
      imageParts: [],
      audioParts: [retainedAudio],
      textAttachmentParts: [],
      action: "save",
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });

    // Assert against the raw parts saveSession echoed back, not against any
    // helper the production edit path itself uses, so this is an
    // independent oracle for "the audio part survives edit save."
    const savedSiblingMessage = vi.mocked(chatSessionService.saveSession).mock.calls[0]?.[0]?.at(-1);
    expect(savedSiblingMessage?.parts).toContainEqual(retainedAudio);
    expect(mockCallbacks.applyCanonicalMessage).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        id: buildMessageId("db-audio-edit"),
        parts: expect.arrayContaining([expect.objectContaining({ media_asset_id: buildMediaAssetId("audio-asset") })]),
      }),
    );
  });
});
