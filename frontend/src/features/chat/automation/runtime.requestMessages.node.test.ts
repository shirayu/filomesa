import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { extractDisplayText } from "../messages/components/messageItemUtils";
import { applyBeforeStreamStartAutomation } from "./runtime";
import type { BeforeStreamStartTriggerEvent, JsonObject, WorkflowDefinition } from "./types";

const createEvent = (): BeforeStreamStartTriggerEvent => ({
  trigger: "trigger.chat.before_stream_start",
  event: {
    chat: {
      selected_model: trustedWireModelId("gpt-4o-mini"),
      conversation_model: trustedWireModelId("gpt-4o-mini"),
      chat_params: { temperature: 0.7 },
      chat_prompt_config: null,
    },
    request: {
      messages: [],
      assistant_message_id: "assistant-1",
      regenerating_source_message_id: null,
      continuation_source_message_id: null,
      has_initial_content: false,
    },
  },
});

const requestContextWorkflow = (requestMessages: JsonObject[]): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId(`request-context-${requestMessages.length}-${String(requestMessages[0]?.role ?? "empty")}`),
  name: "request context workflow",
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
  events: [
    {
      id: "e1",
      trigger: "trigger.chat.before_stream_start",
      when: true,
      steps: [{ type: "step.set.request_context", params: { request_messages: requestMessages } }],
    },
  ],
});

describe("applyBeforeStreamStartAutomation - request-message boundary", () => {
  it("does not validate unchanged persisted request messages as provider patches", async () => {
    const event = createEvent();
    event.event.request.messages = [
      { role: "system", text_content: "imported system", parts: [{ type: "text", text: "imported system" }] },
    ];

    await expect(applyBeforeStreamStartAutomation({ event })).resolves.toMatchObject({
      requestMessagesMode: "unchanged",
      requestMessages: [],
      requestMessagesMutationStartIndex: null,
    });
  });

  it("fails closed for a newly generated provider request patch system message", async () => {
    const event = createEvent();
    const workflow = requestContextWorkflow([
      { role: "system", text_content: "unsupported", parts: [{ type: "text", text: "unsupported" }] },
    ]);

    await expect(applyBeforeStreamStartAutomation({ event, workflows: [workflow] })).rejects.toThrow();
  });

  it("fails closed for newly generated provider request patch parts", async () => {
    const event = createEvent();
    event.event.request.messages = [
      {
        role: "system",
        text_content: "imported system",
        parts: [{ type: "text", text: "imported system" }],
      },
    ];
    const workflow = requestContextWorkflow([
      {
        role: "user",
        text_content: "caption",
        parts: [{ type: "image", media_asset_id: "asset-1", media_type: "image/png" }],
      },
    ]);

    await expect(applyBeforeStreamStartAutomation({ event, workflows: [workflow] })).rejects.toThrow();
  });

  const malformedRequestMessageCases: Array<{ description: string; message: JsonObject }> = [
    { description: "missing parts", message: { role: "user", text_content: "caption" } },
    { description: "empty parts", message: { role: "user", text_content: "caption", parts: [] } },
    { description: "malformed part", message: { role: "user", text_content: "caption", parts: [null] } },
    {
      description: "mixed valid and malformed parts",
      message: { role: "user", text_content: "caption", parts: [{ type: "text", text: "caption" }, null] },
    },
  ];

  it.each(malformedRequestMessageCases)("fails closed for $description request message parts", async ({ message }) => {
    await expect(
      applyBeforeStreamStartAutomation({ event: createEvent(), workflows: [requestContextWorkflow([message])] }),
    ).rejects.toThrow();
  });

  it("rejects an empty request-message replacement before it reaches the stream request", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("empty-request-replacement"),
      name: "empty request replacement",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [{ type: "step.set.request_context", params: { request_messages: [] } }],
        },
      ],
    };

    await expect(applyBeforeStreamStartAutomation({ event: createEvent(), workflows: [workflow] })).rejects.toThrow(
      "must not be empty",
    );
  });

  it("returns only workflow-owned messages and their explicit mutation boundary", async () => {
    const event = createEvent();
    event.event.request.messages = [
      { role: "system", text_content: "history", parts: [{ type: "text", text: "history" }] },
    ];
    const workflow: WorkflowDefinition = {
      ...requestContextWorkflow([
        { role: "user", text_content: "replacement", parts: [{ type: "text", text: "replacement" }] },
      ]),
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
            { type: "step.append.request_message", params: { role: "assistant", content_template: "suffix" } },
          ],
        },
      ],
    };

    const result = await applyBeforeStreamStartAutomation({ event, workflows: [workflow] });

    expect(result.requestMessagesMode).toBe("append");
    expect(result.requestMessagesMutationStartIndex).toBe(0);
    expect(result.requestMessages.map(extractDisplayText)).toEqual(["replacement", "suffix"]);
  });
});
