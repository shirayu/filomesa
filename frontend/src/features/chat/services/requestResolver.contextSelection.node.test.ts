import { describe, expect, it } from "vitest";
import { buildBeforeStreamStartTriggerEvent } from "@/features/chat/automation/events";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { HISTORY_MESSAGE_SELECTION } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { parseMessageId, trustedWireModelId } from "@/types/semantic-types.gen";
import promptFixture from "./fixtures/chatPromptConfig.cases.json";
import { buildRequestMessages, resolveContextSelection } from "./requestMessages";
import { resolveStreamPayload } from "./requestResolver";

const requestSource = { kind: "chat_input", messageId: null, mode: null } as const;

const buildMessage = (id: string, role: Message["role"], text: string): Message => ({
  ...createTestMessage({ id, role }),
  parts: [{ type: "text", text }],
});

const fixtureRole = (role: string): Message["role"] => {
  switch (role) {
    case "user":
      return "user";
    case "assistant":
      return "assistant";
    case "system":
      return "system";
    default:
      throw new Error(`Unsupported fixture role: ${role}`);
  }
};

const fixtureTextPart = (text: string): Message["parts"][number] => ({ type: "text", text });

const buildEvent = (messages: Message[]) =>
  buildBeforeStreamStartTriggerEvent({
    selectedModel: trustedWireModelId("test-model"),
    conversationModel: trustedWireModelId("test-model"),
    chatParams: {},
    requestMessages: messages,
    assistantMessageId: buildMessageId("assistant-context-selection"),
    requestSource,
  });

const historyFixture = () => {
  const sessionId = buildSessionId("saved-session");
  const historyMessages = ["h1", "h2", "h3"].map((id) => ({
    ...buildMessage(id, "user", id),
    session_id: sessionId,
  }));
  const latestMessage = buildMessage("latest", "user", "current");
  return { historyMessages, latestMessage };
};

describe("resolveStreamPayload context selection", () => {
  it("lets a workflow parameter patch override composer values for one request", async () => {
    const { historyMessages, latestMessage } = historyFixture();
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("generation-parameters-override"),
      name: "generation parameters override",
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
              type: "step.set.chat_params",
              params: { patch: { temperature: 0.95, seed: 987 } },
            },
          ],
        },
      ],
    };

    const result = await resolveStreamPayload(
      {
        chatParams: {
          temperature: 0.25,
          top_p: 0.75,
          frequency_penalty: 0.15,
          presence_penalty: 0.35,
          max_completion_tokens: 420,
          seed: 123,
        },
        requestMessages: [...historyMessages, latestMessage],
        requestBuilder: { historyMessages, latestMessage },
        automationWorkflows: [workflow],
      },
      buildEvent([...historyMessages, latestMessage]),
    );

    expect(result.effectiveChatParams).toEqual({
      temperature: 0.95,
      top_p: 0.75,
      frequency_penalty: 0.15,
      presence_penalty: 0.35,
      max_completion_tokens: 420,
      seed: 987,
    });
  });

  it("matches the shared backend prompt transformation fixture", () => {
    const sessionId = buildSessionId("prompt-fixture-session");
    const history = promptFixture.history.map((fixtureMessage) => ({
      ...createTestMessage({ id: fixtureMessage.id, role: fixtureRole(fixtureMessage.role) }),
      id: parseMessageId(fixtureMessage.id),
      session_id: sessionId,
      parts: fixtureMessage.parts.map((part) => fixtureTextPart(part.text)),
    }));
    const current = {
      ...createTestMessage({ id: promptFixture.current.id, role: fixtureRole(promptFixture.current.role) }),
      id: parseMessageId(promptFixture.current.id),
      parts: promptFixture.current.parts.map((part) => fixtureTextPart(part.text)),
    };
    const requestMessages = buildRequestMessages(history, current, {
      manual_prompt_template: promptFixture.template,
    });
    expect(
      requestMessages.map((message) => [
        message.role,
        message.parts.flatMap((part) => (part.type === "text" && "text" in part ? [part.text] : [])),
      ]),
    ).toEqual(promptFixture.expected.templated_messages);

    const selected = resolveContextSelection(history, {
      history_message_selection: HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS,
    });
    expect(selected.contextSelection.message_ids).toEqual(promptFixture.expected.completed_pair_ids);
  });

  it.each([
    { label: "unspecified", count: undefined, selectedIds: ["h1", "h2", "h3", "h4"] },
    { label: "zero", count: 0, selectedIds: [] },
    { label: "one", count: 1, selectedIds: ["h4"] },
    { label: "odd", count: 3, selectedIds: ["h2", "h3", "h4"] },
    { label: "even", count: 2, selectedIds: ["h3", "h4"] },
    { label: "more than available", count: 7, selectedIds: ["h1", "h2", "h3", "h4"] },
  ])("sends the expected $label history and snapshot for saved and temporary chats", async ({ count, selectedIds }) => {
    const roles: Message["role"][] = ["user", "assistant", "user", "assistant"];
    const historyTexts = ["first question", "first answer", "second question", "second answer"];
    const expectedById = new Map([
      ["h1", { role: "user", text: "first question" }],
      ["h2", { role: "assistant", text: "first answer" }],
      ["h3", { role: "user", text: "second question" }],
      ["h4", { role: "assistant", text: "second answer" }],
    ]);

    for (const chatKind of ["saved", "temporary"] as const) {
      const sessionId = chatKind === "saved" ? buildSessionId("saved-active-branch") : null;
      const fixtureEntries = ["h1", "h2", "h3", "h4"].map((fixtureId, index) => ({
        fixtureId,
        message: {
          ...buildMessage(fixtureId, roles[index]!, historyTexts[index]!),
          session_id: sessionId,
        },
      }));
      const historyMessages = fixtureEntries.map(({ message }) => message);
      const latestMessage = buildMessage("latest-active-branch", "user", "current question");
      const config = count === undefined ? undefined : { history_message_count: count };

      const result = await resolveStreamPayload(
        {
          chatParams: {},
          chatPromptConfig: config,
          requestMessages: [...historyMessages, latestMessage],
          requestBuilder: { historyMessages, latestMessage },
        },
        buildEvent([...historyMessages, latestMessage]),
      );

      const expectedHistory = selectedIds.map((id) => ({
        message: fixtureEntries.find((entry) => entry.fixtureId === id)!.message,
        ...expectedById.get(id)!,
      }));
      expect(
        result.effectiveRequestMessages.map((message) => ({
          role: message.role,
          text: extractDisplayText(message),
        })),
      ).toEqual([
        ...expectedHistory.map(({ role, text }) => ({ role, text })),
        { role: "user", text: "current question" },
      ]);
      expect(result.contextSelection).toEqual({
        message_ids: chatKind === "saved" ? expectedHistory.map(({ message }) => message.id!) : [],
        selected_message_count: selectedIds.length,
      });
    }
  });

  it("lets the explicit workflow history count override the composer range", async () => {
    const { historyMessages, latestMessage } = historyFixture();
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("history-count-override"),
      name: "history count override",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [{ type: "step.set.chat_prompt_config", params: { patch: { history_message_count: 1 } } }],
        },
      ],
    };

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        chatPromptConfig: { history_message_count: 3 },
        requestMessages: [...historyMessages, latestMessage],
        requestBuilder: { historyMessages, latestMessage },
        automationWorkflows: [workflow],
      },
      buildEvent([...historyMessages, latestMessage]),
    );

    expect(result.effectiveChatPromptConfig?.history_message_count).toBe(1);
    expect(result.contextSelection).toEqual({
      message_ids: [historyMessages[2]?.id],
      selected_message_count: 1,
    });
    expect(result.effectiveRequestMessages.slice(-2).map((message) => message.id)).toEqual([
      historyMessages[2]?.id,
      latestMessage.id,
    ]);
  });

  it("sends complete pairs plus current input when a workflow selects pair history", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("completed-pair-history-selection"),
      name: "completed pair history selection",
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
              type: "step.set.chat_prompt_config",
              params: {
                patch: {
                  history_message_count: null,
                  history_message_selection: HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS,
                },
              },
            },
          ],
        },
      ],
    };

    for (const chatKind of ["saved", "temporary"] as const) {
      const sessionId = chatKind === "saved" ? buildSessionId("saved-plamo-history") : null;
      const historyMessages = [
        { ...buildMessage("orphan", "assistant", "orphan response"), session_id: sessionId },
        { ...buildMessage("pair-user", "user", "completed source"), session_id: sessionId },
        { ...buildMessage("pair-assistant", "assistant", "completed translation"), session_id: sessionId },
        { ...buildMessage("unfinished-user", "user", "unfinished source"), session_id: sessionId },
      ];
      const latestMessage = buildMessage("latest-plamo-user", "user", "current source");
      const result = await resolveStreamPayload(
        {
          chatParams: {},
          chatPromptConfig: { history_message_count: 0 },
          requestMessages: [...historyMessages, latestMessage],
          requestBuilder: { historyMessages, latestMessage },
          automationWorkflows: [workflow],
        },
        buildEvent([...historyMessages, latestMessage]),
      );

      expect(result.effectiveRequestMessages.map((message) => [message.role, extractDisplayText(message)])).toEqual([
        ["user", "completed source"],
        ["assistant", "completed translation"],
        ["user", "current source"],
      ]);
      expect(result.contextSelection).toEqual({
        message_ids: chatKind === "saved" ? [historyMessages[1]?.id, historyMessages[2]?.id] : [],
        selected_message_count: 2,
      });
    }
  });

  it("records only the ordered saved-history projection, excluding current and synthetic messages", async () => {
    const { historyMessages, latestMessage } = historyFixture();
    const result = await resolveStreamPayload(
      {
        chatParams: {},
        chatPromptConfig: {
          history_message_count: 2,
          manual_prompt_template: { before_system: "synthetic system" },
        },
        requestMessages: [...historyMessages, latestMessage],
        requestBuilder: { historyMessages, latestMessage },
      },
      buildEvent([...historyMessages, latestMessage]),
    );

    expect(result.effectiveRequestMessages[0]).toMatchObject({ role: "system", session_id: null });
    expect(result.effectiveRequestMessages.slice(1, 3).map((message) => message.id)).toEqual([
      historyMessages[1]?.id,
      historyMessages[2]?.id,
    ]);
    expect(result.effectiveRequestMessages.at(-1)?.id).toBe(latestMessage.id);
    expect(result.contextSelection).toEqual({
      message_ids: [historyMessages[1]?.id, historyMessages[2]?.id],
      selected_message_count: 2,
    });
  });

  it("records temporary selected history count without persisting temporary IDs", async () => {
    const historyMessages = [
      buildMessage("temporary-1", "user", "first"),
      buildMessage("temporary-2", "assistant", "second"),
    ];
    const latestMessage = buildMessage("latest-temporary", "user", "current");

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        chatPromptConfig: { history_message_count: 2 },
        requestMessages: [...historyMessages, latestMessage],
        requestBuilder: { historyMessages, latestMessage },
      },
      buildEvent([...historyMessages, latestMessage]),
    );

    expect(result.contextSelection).toEqual({ message_ids: [], selected_message_count: 2 });
    expect(result.effectiveRequestMessages.map((message) => message.id)).toEqual([
      historyMessages[0]?.id,
      historyMessages[1]?.id,
      latestMessage.id,
    ]);
  });

  it("counts only selected history that remains after workflow replacement", async () => {
    const { historyMessages, latestMessage } = historyFixture();
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("replace-selected-history"),
      name: "replace selected history",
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
                  {
                    role: "user",
                    text_content: "workflow replacement",
                    parts: [{ type: "text", text: "replacement" }],
                  },
                ],
              },
            },
          ],
        },
      ],
    };

    const result = await resolveStreamPayload(
      {
        chatParams: {},
        chatPromptConfig: { history_message_count: 2 },
        requestMessages: [...historyMessages, latestMessage],
        requestBuilder: { historyMessages, latestMessage },
        automationWorkflows: [workflow],
      },
      buildEvent([...historyMessages, latestMessage]),
    );

    expect(result.effectiveRequestMessages).toHaveLength(1);
    expect(result.effectiveRequestMessages[0]).toMatchObject({ role: "user" });
    expect(result.contextSelection).toEqual({ message_ids: [], selected_message_count: 0 });
  });
});
