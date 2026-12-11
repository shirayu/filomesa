import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { resetChatSaveCoordinatorForTest } from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createChatStream } from "@/features/chat/streaming/chatStream";
import {
  buildMessageId,
  buildSessionId,
  buildTextAttachmentFilename,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import { MESSAGE_ROLE, PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import { trustedSessionRevision, trustedWireModelId } from "@/types/semantic-types.gen";
import { useChatFacade } from "./useChatFacade";

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
}));

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: vi.fn(),
    normalizeError: vi.fn(),
  }),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
    saveSession: vi.fn(),
  },
}));

describe("useChatFacade - save-only send", () => {
  const sessionId = buildSessionId("session-1");
  const defaultProps = {
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    chatParams: { temperature: 0.7, max_tokens: 100 },
    chatPromptConfig: null,
    onSessionGone: vi.fn(),
    queryClient: new QueryClient(),
    isTempMode: false,
    currentSessionId: sessionId,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });

  it("saves a non-generating message through the existing session save boundary", async () => {
    vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => {
      const message = messages.at(-1)!;
      return {
        session: {
          id: sessionId,
          user_id: buildUserId("user-1"),
          title: null,
          created_at: "2026-02-20T00:00:00Z",
          last_activity: "2026-02-20T00:00:00Z",
          revision: trustedSessionRevision(2),
        },
        saved_message_count: messages.length,
        saved_messages: [
          { ...message, id: buildMessageId("saved-note"), session_id: sessionId, user_id: buildUserId("user-1") },
        ],
      };
    });
    const { result } = renderHook(() => useChatFacade(defaultProps));

    let sendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      sendResult = await result.current.sendMessage("Manual note", MESSAGE_ROLE.USER, {
        shouldGenerateResponse: false,
      });
    });

    expect(chatSessionService.saveSession).toHaveBeenCalledWith(expect.any(Array), sessionId);
    expect(result.current.messages[0]).toMatchObject({ id: buildMessageId("saved-note"), session_id: sessionId });
    expect(sendResult).toMatchObject({ status: "saved", actionKind: "save-only-message", sessionId });
    expect(createChatStream).not.toHaveBeenCalled();
  });

  it("rejects a second persisted send while a save-only action is in flight", async () => {
    let rejectSave: (error: Error) => void = () => undefined;
    const pendingSave = new Promise<never>((_, reject) => {
      rejectSave = reject;
    });
    vi.mocked(chatSessionService.saveSession).mockReturnValue(pendingSave);
    const { result } = renderHook(() => useChatFacade(defaultProps));

    let firstSend: Promise<Awaited<ReturnType<typeof result.current.sendMessage>>>;
    act(() => {
      firstSend = result.current.sendMessage("Pending note", MESSAGE_ROLE.USER, { shouldGenerateResponse: false });
    });
    await Promise.resolve();

    let secondResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      secondResult = await result.current.sendMessage("Do not queue", MESSAGE_ROLE.USER);
    });

    expect(secondResult).toEqual({ admission: "not-requested", reason: "busy", status: "noop" });
    rejectSave(new Error("save failed"));
    await act(async () => {
      await firstSend;
    });
  });

  it("saves and applies a text attachment through the save-only boundary", async () => {
    const attachment = {
      type: "text_attachment" as const,
      filename: buildTextAttachmentFilename("notes.md"),
      text: "Persist this attachment",
    };
    vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => {
      const message = messages.at(-1)!;
      return {
        session: {
          id: sessionId,
          user_id: buildUserId("user-1"),
          title: null,
          created_at: "2026-02-20T00:00:00Z",
          last_activity: "2026-02-20T00:00:00Z",
          revision: trustedSessionRevision(2),
        },
        saved_message_count: messages.length,
        saved_messages: [{ ...message, id: buildMessageId("saved-attachment"), session_id: sessionId }],
      };
    });
    const { result } = renderHook(() => useChatFacade(defaultProps));

    let sendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      sendResult = await result.current.sendMessage("Attachment note", MESSAGE_ROLE.USER, {
        shouldGenerateResponse: false,
        attachmentParts: [attachment],
      });
    });

    expect(chatSessionService.saveSession).toHaveBeenCalledWith(
      [
        expect.objectContaining({
          parts: [expect.objectContaining({ type: "text" }), attachment],
        }),
      ],
      sessionId,
    );
    expect(result.current.messages[0]).toMatchObject({
      id: buildMessageId("saved-attachment"),
      parts: [expect.objectContaining({ type: "text" }), attachment],
    });
    expect(sendResult).toMatchObject({ status: "saved", actionKind: "save-only-message" });
  });

  it("blocks a normal send after save-only failure while the temporary parent remains visible", async () => {
    vi.mocked(chatSessionService.saveSession).mockRejectedValueOnce(new Error("save failed"));
    const { result } = renderHook(() => useChatFacade(defaultProps));

    let failedSend: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      failedSend = await result.current.sendMessage("Unsaved note", MESSAGE_ROLE.USER, {
        shouldGenerateResponse: false,
      });
    });

    expect(failedSend).toMatchObject({
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
    });
    expect(result.current.messages[0].session_id).toBeNull();

    let nextSend: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      nextSend = await result.current.sendMessage("Do not use temporary parent", MESSAGE_ROLE.USER);
    });

    expect(nextSend).toEqual({ admission: "blocked-before-admission", reason: "invalid-message" });
    expect(chatSessionService.saveSession).toHaveBeenCalledOnce();
  });
});
