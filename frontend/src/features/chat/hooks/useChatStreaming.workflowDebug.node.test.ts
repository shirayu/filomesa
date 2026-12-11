import { describe, expect, it } from "vitest";
import { buildBeforeStreamStartTriggerEvent } from "@/features/chat/automation/events";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resolveStreamPayload } from "../services/requestResolver";

const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

const buildMessage = (overrides: { id: string; role: Message["role"]; parts: Message["parts"] }): Message => ({
  ...createTestMessage({ id: overrides.id, role: overrides.role }),
  parts: overrides.parts,
});

const appendWorkflow = (text: string): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId(`append-${text}`),
  name: "append workflow",
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
  events: [
    {
      id: "e1",
      trigger: "trigger.chat.before_stream_start",
      when: true,
      steps: [
        {
          type: "step.append.request_message",
          params: { role: "assistant", content_template: text },
        },
      ],
    },
  ],
});

const replaceWorkflow = (text: string): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId(`replace-${text}`),
  name: "replace workflow",
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
  events: [
    {
      id: "e1",
      trigger: "trigger.chat.before_stream_start",
      when: true,
      steps: [
        {
          type: "step.set.request_context",
          params: {
            request_messages: [{ role: "user", text_content: text, parts: [{ type: "text", text }] }],
          },
        },
      ],
    },
  ],
});

const replaceThenAppendWorkflow: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("replace-then-append"),
  name: "replace then append workflow",
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
  events: [
    {
      id: "e1",
      trigger: "trigger.chat.before_stream_start",
      when: true,
      steps: [
        {
          type: "step.set.request_context",
          params: {
            request_messages: [
              { role: "user", text_content: "replacement", parts: [{ type: "text", text: "replacement" }] },
            ],
          },
        },
        {
          type: "step.append.request_message",
          params: { role: "assistant", content_template: "suffix" },
        },
      ],
    },
  ],
};

describe("resolveStreamPayload - request-message mode contract", () => {
  it("preserves an existing system history message when only disabled workflows are loaded", async () => {
    const systemMessage = buildMessage({
      id: "system-history",
      role: "system",
      parts: [{ type: "text", text: "imported system" }],
    });
    const latestMessage = buildMessage({
      id: "latest",
      role: "user",
      parts: [{ type: "text", text: "hello" }],
    });
    const beforeStreamStartEvent = buildBeforeStreamStartTriggerEvent({
      selectedModel: trustedWireModelId("test-model"),
      conversationModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [systemMessage, latestMessage],
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        requestMessages: [systemMessage, latestMessage],
        requestBuilder: { historyMessages: [systemMessage], latestMessage },
        automationWorkflows: [{ ...appendWorkflow("unused"), enabled: false }],
      },
      beforeStreamStartEvent,
    );

    expect(result.requestMessagesMode).toBe("unchanged");
    expect(result.automationRequestMessagesDelta).toEqual([]);
    expect(result.effectiveRequestMessages).toEqual([systemMessage, latestMessage]);
  });

  it("preserves an existing system history message when a selected workflow changes only chat params", async () => {
    const systemMessage = buildMessage({
      id: "system-history",
      role: "system",
      parts: [{ type: "text", text: "imported system" }],
    });
    const latestMessage = buildMessage({
      id: "latest",
      role: "user",
      parts: [{ type: "text", text: "hello" }],
    });
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("chat-params-only"),
      name: "chat params only",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [{ type: "step.set.chat_params", params: { patch: { temperature: 0.2 } } }],
        },
      ],
    };
    const beforeStreamStartEvent = buildBeforeStreamStartTriggerEvent({
      selectedModel: trustedWireModelId("test-model"),
      conversationModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [systemMessage, latestMessage],
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        requestMessages: [systemMessage, latestMessage],
        requestBuilder: { historyMessages: [systemMessage], latestMessage },
        automationWorkflows: [workflow],
      },
      beforeStreamStartEvent,
    );

    expect(result.requestMessagesMode).toBe("unchanged");
    expect(result.effectiveRequestMessages).toEqual([systemMessage, latestMessage]);
  });

  it("preserves image and input_audio parts in the effective request when no workflow runs (unchanged)", async () => {
    const historyMessages: Message[] = [];
    const latestMessage = buildMessage({
      id: "latest",
      role: "user",
      parts: [
        { type: "text", text: "caption" },
        { type: "image", media_asset_id: "asset-1", media_type: "image/png" },
        { type: "input_audio", media_asset_id: "asset-2", media_type: "audio/wav", format: "wav" },
      ],
    });

    const beforeStreamStartEvent = buildBeforeStreamStartTriggerEvent({
      selectedModel: trustedWireModelId("test-model"),
      conversationModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [latestMessage],
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        requestMessages: [latestMessage],
        requestBuilder: { historyMessages, latestMessage },
      },
      beforeStreamStartEvent,
    );

    expect(result.requestMessagesMode).toBe("unchanged");
    expect(result.automationRequestMessagesDelta).toEqual([]);
    expect(result.effectiveRequestMessages).toHaveLength(1);
    expect(result.effectiveRequestMessages[0]?.parts).toEqual(latestMessage.parts);
  });

  it("preserves original attachments and appends the workflow delta for append mode", async () => {
    const systemMessage = buildMessage({
      id: "system-history",
      role: "system",
      parts: [{ type: "text", text: "imported system" }],
    });
    const latestMessage = buildMessage({
      id: "latest",
      role: "user",
      parts: [{ type: "image", media_asset_id: "asset-1", media_type: "image/png" }],
    });

    const beforeStreamStartEvent = buildBeforeStreamStartTriggerEvent({
      selectedModel: trustedWireModelId("test-model"),
      conversationModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [systemMessage, latestMessage],
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        requestMessages: [latestMessage],
        requestBuilder: { historyMessages: [systemMessage], latestMessage },
        automationWorkflows: [appendWorkflow("policy notice")],
      },
      beforeStreamStartEvent,
    );

    expect(result.requestMessagesMode).toBe("append");
    expect(result.effectiveRequestMessages).toHaveLength(3);
    expect(result.effectiveRequestMessages[0]).toEqual(systemMessage);
    expect(result.effectiveRequestMessages[1]?.parts).toEqual(latestMessage.parts);
    expect(result.automationRequestMessagesDelta).toHaveLength(1);
    expect(
      result.automationRequestMessagesDelta[0] && extractDisplayText(result.automationRequestMessagesDelta[0]),
    ).toBe("policy notice");
    expect(result.effectiveRequestMessages[2] && extractDisplayText(result.effectiveRequestMessages[2])).toBe(
      "policy notice",
    );
  });

  it("drops original attachments and sends only the replacement messages for replace mode", async () => {
    const latestMessage = buildMessage({
      id: "latest",
      role: "user",
      parts: [{ type: "image", media_asset_id: "asset-1", media_type: "image/png" }],
    });

    const beforeStreamStartEvent = buildBeforeStreamStartTriggerEvent({
      selectedModel: trustedWireModelId("test-model"),
      conversationModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [latestMessage],
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        requestMessages: [latestMessage],
        requestBuilder: { historyMessages: [], latestMessage },
        automationWorkflows: [replaceWorkflow("replacement only")],
      },
      beforeStreamStartEvent,
    );

    expect(result.requestMessagesMode).toBe("replace");
    expect(result.effectiveRequestMessages).toHaveLength(1);
    expect(result.effectiveRequestMessages[0] && extractDisplayText(result.effectiveRequestMessages[0])).toBe(
      "replacement only",
    );
    expect(result.effectiveRequestMessages.some((m) => m.parts.some((p) => p.type === "image"))).toBe(false);
  });

  it("uses the explicit mode signal instead of role/text prefix matching for duplicate-looking messages", async () => {
    // The workflow appends a message whose role+text duplicates the original latest
    // message; a prefix-comparison heuristic could misclassify this. The explicit
    // mode/index-based delta must still report exactly one appended message.
    const latestMessage = buildMessage({
      id: "latest",
      role: "assistant",
      parts: [{ type: "text", text: "same text" }],
    });

    const beforeStreamStartEvent = buildBeforeStreamStartTriggerEvent({
      selectedModel: trustedWireModelId("test-model"),
      conversationModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [latestMessage],
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        requestMessages: [latestMessage],
        requestBuilder: { historyMessages: [], latestMessage },
        automationWorkflows: [appendWorkflow("same text")],
      },
      beforeStreamStartEvent,
    );

    expect(result.requestMessagesMode).toBe("append");
    expect(result.automationRequestMessagesDelta).toHaveLength(1);
    expect(result.effectiveRequestMessages).toHaveLength(2);
  });

  it("keeps the replacement and later append in order using the explicit mutation boundary", async () => {
    const systemMessage = buildMessage({
      id: "system-history",
      role: "system",
      parts: [{ type: "text", text: "imported system" }],
    });
    const latestMessage = buildMessage({
      id: "latest",
      role: "user",
      parts: [{ type: "text", text: "hello" }],
    });
    const beforeStreamStartEvent = buildBeforeStreamStartTriggerEvent({
      selectedModel: trustedWireModelId("test-model"),
      conversationModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [systemMessage, latestMessage],
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        requestMessages: [systemMessage, latestMessage],
        requestBuilder: { historyMessages: [systemMessage], latestMessage },
        automationWorkflows: [replaceThenAppendWorkflow],
      },
      beforeStreamStartEvent,
    );

    expect(result.requestMessagesMode).toBe("append");
    expect(result.automationRequestMessagesDelta.map(extractDisplayText)).toEqual(["replacement", "suffix"]);
    expect(result.effectiveRequestMessages.map(extractDisplayText)).toEqual([
      "imported system",
      "hello",
      "replacement",
      "suffix",
    ]);
  });

  it("fails the whole automation run instead of shortening the request when a request message is invalid", async () => {
    const invalidWorkflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("invalid-role"),
      name: "invalid role via set.request_context",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              type: "step.set.request_context",
              params: {
                request_messages: [
                  { role: "user", text_content: "ok", parts: [{ type: "text", text: "ok" }] },
                  { role: "tool", text_content: "bad-role", parts: [{ type: "text", text: "bad-role" }] },
                ],
              },
            },
          ],
        },
      ],
    };

    const latestMessage = buildMessage({ id: "latest", role: "user", parts: [{ type: "text", text: "hi" }] });
    const beforeStreamStartEvent = buildBeforeStreamStartTriggerEvent({
      selectedModel: trustedWireModelId("test-model"),
      conversationModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [latestMessage],
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    await expect(
      resolveStreamPayload(
        {
          chatParams: {},
          requestMessages: [latestMessage],
          requestBuilder: { historyMessages: [], latestMessage },
          automationWorkflows: [invalidWorkflow],
        },
        beforeStreamStartEvent,
      ),
    ).rejects.toThrow();
  });
});
