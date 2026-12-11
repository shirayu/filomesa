import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { DurableActionKind } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { createChatStream } from "./chatStream";

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
  sendChatMessageApiSessionsSessionIdMessagesPost: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({ apiClient: { baseUrl: "http://localhost:8000" } }));

import { sendChatMessageApiSessionsSessionIdMessagesPost } from "@/types/api/sdk.gen";

const message: Message = {
  id: buildMessageId("user-new"),
  role: "user",
  parts: [{ type: "text", text: "hello" }],
  session_id: null,
  user_id: null,
  parent_chat_message_id: buildMessageId("parent"),
  created_at: new Date().toISOString(),
};

const doneResponse = () => ({
  data: new ReadableStream({ start: (controller) => controller.close() }),
  request: new Request("https://example.test"),
  response: new Response(),
});

describe("createChatStream durable action target", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(sendChatMessageApiSessionsSessionIdMessagesPost).mockResolvedValue(doneResponse());
  });

  it.each([
    [
      "send",
      null,
      {
        action_kind: "send",
        user_message_id: buildMessageId("user-new"),
        parent_message_id: buildMessageId("parent"),
        assistant_message_id: buildMessageId("assistant-new"),
      },
    ],
    [
      "edit-submit",
      buildMessageId("user-source"),
      {
        action_kind: "edit-submit",
        source_user_message_id: buildMessageId("user-source"),
        edited_user_message_id: buildMessageId("user-new"),
        parent_message_id: buildMessageId("parent"),
        assistant_message_id: buildMessageId("assistant-new"),
      },
    ],
    [
      "resend",
      buildMessageId("user-source"),
      {
        action_kind: "resend",
        source_user_message_id: buildMessageId("user-source"),
        resent_user_message_id: buildMessageId("user-new"),
        parent_message_id: buildMessageId("parent"),
        assistant_message_id: buildMessageId("assistant-new"),
      },
    ],
    [
      "regenerate",
      buildMessageId("assistant-source"),
      {
        action_kind: "regenerate",
        source_assistant_message_id: buildMessageId("assistant-source"),
        parent_user_message_id: buildMessageId("user-new"),
        assistant_message_id: buildMessageId("assistant-new"),
      },
    ],
  ] as const)("builds the %s target from semantic message identities", async (actionKind, sourceId, target) => {
    await createChatStream({
      selectedModel: "openai/gpt-4",
      chatParams: {},
      messages: [message],
      abortSignal: new AbortController().signal,
      sessionId: buildSessionId("session"),
      assistantMessageId: buildMessageId("assistant-new"),
      expectedRevision: trustedSessionRevision(1),
      actionKind: actionKind satisfies DurableActionKind,
      actionSourceMessageId: sourceId,
    });

    const body = vi.mocked(sendChatMessageApiSessionsSessionIdMessagesPost).mock.calls[0]?.[0].body;
    expect(body).toMatchObject({ target, model: "openai/gpt-4" });
  });

  it("rejects source-bound actions without a source identity", async () => {
    await expect(
      createChatStream({
        selectedModel: "openai/gpt-4",
        chatParams: {},
        messages: [message],
        abortSignal: new AbortController().signal,
        sessionId: buildSessionId("session"),
        assistantMessageId: buildMessageId("assistant-new"),
        expectedRevision: trustedSessionRevision(1),
        actionKind: "resend",
      }),
    ).rejects.toThrow("resend requires a source user message ID");
    expect(sendChatMessageApiSessionsSessionIdMessagesPost).not.toHaveBeenCalled();
  });
});
