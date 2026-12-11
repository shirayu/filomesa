import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildSessionId, buildUserId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import {
  buildResendConversation,
  buildResendMessage,
  resendUserMessageDefaultProps,
  resetResendUserMessageTest,
} from "./useChat.resendUserMessage.testUtils";
import { useChatFacade } from "./useChatFacade";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: (_error: unknown, defaultMessage: string) => ({
    message: defaultMessage,
    retryable: false,
    source: "client",
  }),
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

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    getChatHistory: vi.fn().mockResolvedValue({ session: { revision: 1 } }),
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
    saveSession: vi.fn(),
  },
}));

import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";

describe("useChatFacade - resendUserMessage workflow", () => {
  beforeEach(() => {
    resetResendUserMessageTest();
  });

  it("should send the raw current message and workflow prompt config when resending", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.resend.prompt-template"),
      name: "Resend prompt template patch",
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
        ...resendUserMessageDefaultProps,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
        automationWorkflows: [workflow],
      }),
    );

    const userMessage1 = buildResendMessage({ id: buildMessageId("user-1"), role: "user", text: "Q1" });
    const assistantMessage1 = buildResendMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      text: "A1",
      parent_chat_message_id: buildMessageId("user-1"),
    });
    const userMessage2 = buildResendMessage({
      id: buildMessageId("user-2"),
      role: "user",
      text: "Q2",
      parent_chat_message_id: buildMessageId("assistant-1"),
    });
    const assistantMessage2 = buildResendMessage({
      id: buildMessageId("assistant-2"),
      role: "assistant",
      text: "A2",
      parent_chat_message_id: buildMessageId("user-2"),
    });
    const userMessage3 = buildResendMessage({
      id: buildMessageId("user-3"),
      role: "user",
      text: "Q3",
      parent_chat_message_id: buildMessageId("assistant-2"),
    });
    const assistantMessage3 = buildResendMessage({
      id: buildMessageId("assistant-3"),
      role: "assistant",
      text: "A3",
      parent_chat_message_id: buildMessageId("user-3"),
    });
    const messages = [
      userMessage1,
      assistantMessage1,
      userMessage2,
      assistantMessage2,
      userMessage3,
      assistantMessage3,
    ];

    act(() => {
      result.current.loadMessages(messages);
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
      saved_messages: messages,
      saved_message_count: messages.length,
    });
    vi.mocked(createChatStream).mockResolvedValue((async function* () {})());
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.resendUserMessage(buildMessageId("user-3"));
    });

    const streamArgs = vi.mocked(createChatStream).mock.calls.at(-1)?.[0];
    expect(streamArgs?.messages).toHaveLength(1);
    const [latestMessage] = streamArgs?.messages ?? [];
    expect(latestMessage).toMatchObject({ role: "user" });
    expect(latestMessage && extractDisplayText(latestMessage)).toBe("Q3");
    expect(streamArgs?.chatPromptConfig).toMatchObject({
      history_message_count: 2,
      manual_prompt_template: {
        before_user: "[u]",
        after_user: "[/u]",
      },
    });
  });

  it("should not add assistant placeholder when user_message_submitted workflow fails on resend", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.user_message_submitted.resend.fail"),
      name: "Resend user_message_submitted fail",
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
        ...resendUserMessageDefaultProps,
        isTempMode: true,
        automationWorkflows: [workflow],
      }),
    );
    const { userMessage1, assistantMessage1, userMessage2, assistantMessage2 } = buildResendConversation();

    act(() => {
      result.current.loadMessages([userMessage1, assistantMessage1, userMessage2, assistantMessage2]);
    });

    await expect(
      act(async () => {
        await result.current.resendUserMessage(buildMessageId("user-2"));
      }),
    ).rejects.toThrow(`workflow '${buildWorkflowId("trigger.chat.user_message_submitted.resend.fail")}' failed`);

    expect(createChatStream).not.toHaveBeenCalled();
    expect(result.current.messages.some((message) => extractDisplayText(message) === "New answer")).toBe(false);
    expect(result.current.resendingMessageId).toBe(null);
  });
});
