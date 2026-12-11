import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildMessageId, buildSessionId, buildUserId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
import { trustedSessionRevision, trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
import { useChatFacade } from "./useChatFacade";

// Mock react-i18next
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// Mock useApiErrorHandler
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: (error: unknown, defaultMessage: string): string => {
      if (error instanceof Error) {
        return error.message;
      }
      if (typeof error === "string") {
        return error;
      }
      return defaultMessage;
    },
  }),
}));

// Mock the chatStream service
vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

// Mock the chatSessionService
vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    getChatSessionMetadata: vi.fn().mockResolvedValue({
      id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
      title: null,
      created_at: "",
      last_activity: "",
      revision: trustedSessionRevision(1),
    }),
    saveSession: vi.fn(),
  },
}));

import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";

describe("useChatFacade - editMessage", () => {
  const mockChatParams: ChatParams = {
    temperature: 0.7,
    max_tokens: 100,
  };

  const testQueryClient = new QueryClient();
  const defaultProps = {
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    chatParams: mockChatParams,
    chatPromptConfig: null,
    onSessionGone: vi.fn(),
    queryClient: testQueryClient,
  };

  let messageCounter = 0;
  const buildMessage = (overrides: Partial<Message> & { text?: string }): Message => {
    const { text, ...rest } = overrides;
    return {
      id: overrides.id ?? buildMessageId(`msg-${messageCounter++}`),
      role: overrides.role ?? "user",
      parts: [{ type: "text", text: text ?? "" }],
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: new Date().toISOString(),
      isStreaming: false,
      ...rest,
    };
  };

  beforeEach(() => {
    messageCounter = 0;
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    // Suppress console errors during tests
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("should create sibling message with edited content", async () => {
    const { result } = renderHook(() =>
      useChatFacade({ ...defaultProps, isTempMode: false, currentSessionId: buildSessionId("session-1") }),
    );

    const userMessage = buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Original content" }],
      parent_chat_message_id: null,
    });

    act(() => {
      result.current.loadMessages([userMessage]);
    });

    vi.mocked(chatSessionService.saveSession).mockResolvedValue({
      session: {
        id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        title: null,
        created_at: "",
        last_activity: "",
        revision: trustedSessionRevision(1),
      },
      saved_messages: [
        userMessage,
        {
          ...userMessage,
          id: buildMessageId("user-1-edited"),
          parts: [{ type: "text", text: "Edited content" }],
        },
      ],
      saved_message_count: 2,
    });

    await act(async () => {
      await result.current.editMessage({
        source: userMessage,
        textContent: "Edited content",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
    });

    // Active branch should have just the edited sibling message
    // (original and sibling are both root nodes, active is set to sibling)
    expect(result.current.messages.length).toBe(1);

    const editedMessage = result.current.messages[result.current.messages.length - 1];
    expect(editedMessage && extractDisplayText(editedMessage)).toBe("Edited content");
    expect(editedMessage?.edited_source_message_id).toBe(buildMessageId("user-1"));
  });

  it("should not create sibling if content unchanged", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    const userMessage = buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Same content" }],
      parent_chat_message_id: null,
    });

    act(() => {
      result.current.loadMessages([userMessage]);
    });

    await act(async () => {
      await result.current.editMessage({
        source: userMessage,
        textContent: "Same content",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
    });

    // Should not change
    expect(result.current.messages.length).toBe(1);
    expect(chatSessionService.saveSession).not.toHaveBeenCalled();
  });

  it("should work in temp mode without saving", async () => {
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, isTempMode: true }));

    const userMessage = buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Original" }],
      parent_chat_message_id: null,
    });

    act(() => {
      result.current.loadMessages([userMessage]);
    });

    await act(async () => {
      await result.current.editMessage({
        source: userMessage,
        textContent: "Edited",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
      });
    });

    // Should create sibling but not save
    // Active branch has just the sibling (both are root nodes)
    expect(result.current.messages.length).toBe(1);
    expect(chatSessionService.saveSession).not.toHaveBeenCalled();
  });

  it("returns failed save status when edit submit stream fails after edit save succeeds", async () => {
    const { result } = renderHook(() =>
      useChatFacade({ ...defaultProps, isTempMode: false, currentSessionId: buildSessionId("session-1") }),
    );

    const userMessage = buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Original content" }],
      parent_chat_message_id: null,
    });

    act(() => {
      result.current.loadMessages([userMessage]);
    });

    vi.mocked(chatSessionService.saveSession).mockResolvedValue({
      session: {
        id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        title: null,
        created_at: "",
        last_activity: "",
        revision: trustedSessionRevision(1),
      },
      saved_messages: [
        userMessage,
        {
          ...userMessage,
          id: buildMessageId("user-1-edited"),
          parts: [{ type: "text", text: "Edited content" }],
        },
      ],
      saved_message_count: 2,
    });
    vi.mocked(createChatStream).mockRejectedValueOnce(new Error("assistant stream failed"));

    let editResult: Awaited<ReturnType<typeof result.current.editMessage>> | undefined;
    await act(async () => {
      editResult = await result.current.editMessage({
        source: userMessage,
        textContent: "Edited content",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save-and-submit",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
    });

    expect(editResult).toMatchObject({
      status: "saved-and-submitted",
      saveStatus: "failed",
    });
  });

  it("should apply workflow prompt template when edit triggers response", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.edit.prompt-template"),
      name: "Edit prompt template patch",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              type: "step.set.chat_prompt_config",
              params: {
                patch: {
                  history_message_count: 2,
                  manual_prompt_template: {
                    before_user: "[u]",
                    after_user: "[/u]",
                  },
                },
              },
            },
          ],
        },
      ],
    };

    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        isTempMode: true,
        automationWorkflows: [workflow],
      }),
    );

    const userMessage1 = buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Q1" }],
      parent_chat_message_id: null,
    });
    const assistantMessage1 = buildMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      parts: [{ type: "text", text: "A1" }],
      parent_chat_message_id: buildMessageId("user-1"),
    });
    const userMessage2 = buildMessage({
      id: buildMessageId("user-2"),
      role: "user",
      parts: [{ type: "text", text: "Q2" }],
      parent_chat_message_id: buildMessageId("assistant-1"),
    });

    act(() => {
      result.current.loadMessages([userMessage1, assistantMessage1, userMessage2]);
    });

    const mockAsyncGenerator = (async function* () {})();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.editMessage({
        source: userMessage2,
        textContent: "Q2-edited",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save-and-submit",
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
      });
    });

    const streamArgs = vi.mocked(createChatStream).mock.calls.at(-1)?.[0];
    expect(streamArgs?.messages).toHaveLength(3);
    const [msg0, msg1, msg2] = streamArgs?.messages ?? [];
    expect(msg0).toMatchObject({ role: "user" });
    expect(msg0 && extractDisplayText(msg0)).toBe("[u]Q1[/u]");
    expect(msg1).toMatchObject({ role: "assistant" });
    expect(msg1 && extractDisplayText(msg1)).toBe("A1");
    expect(msg2).toMatchObject({ role: "user" });
    expect(msg2 && extractDisplayText(msg2)).toBe("[u]Q2-edited[/u]");
  });

  it("should keep only the edited user message when user_message_submitted workflow fails", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.user_message_submitted.edit.fail"),
      name: "Edit user_message_submitted fail",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "user-message-submitted",
          trigger: "trigger.chat.user_message_submitted",
          when: true,
          steps: [{ type: "step.unsupported" }],
        },
      ],
    };

    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        isTempMode: true,
        automationWorkflows: [workflow],
      }),
    );

    const userMessage = buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Original content" }],
      parent_chat_message_id: null,
    });

    act(() => {
      result.current.loadMessages([userMessage]);
    });

    await act(async () => {
      await result.current.editMessage({
        source: userMessage,
        textContent: "Edited content",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save-and-submit",
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
      });
    });

    expect(createChatStream).not.toHaveBeenCalled();
    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0]).toMatchObject({
      role: "user",
      parts: [{ type: "text", text: "Edited content" }],
    });
    expect(result.current.error?.message).toContain(
      `workflow '${buildWorkflowId("trigger.chat.user_message_submitted.edit.fail")}' failed`,
    );
  });
});
