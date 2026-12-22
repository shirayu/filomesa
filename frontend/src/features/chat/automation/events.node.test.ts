import { describe, expect, it } from "vitest";
import {
  buildDurationMilliseconds,
  buildMessageId,
  buildSessionId,
  buildTokenCount,
  buildWorkflowId,
} from "@/test/utils/semantic-type-builders";
import { createUserMessage } from "@/types/chat";
import { trustedWireModelId, trustedWorkflowInteractionId } from "@/types/semantic-types.gen";
import { WHEN_FIELD_SPECS_BY_TRIGGER, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import {
  buildBeforeStreamStartTriggerEvent,
  buildSessionOpenedEvent,
  buildStreamChunkReceivedTriggerEvent,
  buildStreamFinishedTriggerEvent,
  buildUserMessageSubmittedTriggerEvent,
  buildWorkflowUiActionEvent,
} from "./events";
import { assertJsonObject } from "./executor.shared";

describe("automation events", () => {
  it("builds stream_chunk_received payload with chat and stream context", () => {
    const event = buildStreamChunkReceivedTriggerEvent({
      selectedModel: trustedWireModelId("gpt-4o-mini"),
      chatParams: { temperature: 0.3 },
      chatPromptConfig: null,
      assistantMessageId: buildMessageId("assistant-1"),
      sequence: 2,
      contentDelta: "B",
      reasoningDelta: "R",
      accumulatedContent: "AB",
      accumulatedReasoning: "RR",
      finishReason: null,
    });

    expect(event).toEqual({
      trigger: "trigger.chat.stream_chunk_received",
      event: {
        chat: {
          selected_model: "gpt-4o-mini",
          chat_params: { temperature: 0.3 },
          chat_prompt_config: null,
          assistant_message_id: buildMessageId("assistant-1"),
          regenerating_source_message_id: null,
          continuation_source_message_id: null,
        },
        stream: {
          sequence: 2,
          content_delta: "B",
          reasoning_delta: "R",
          content: "AB",
          reasoning: "RR",
          finish_reason: null,
          structured_output: null,
        },
      },
    });
  });

  it("carries the given structured_output projection in the stream_chunk_received payload", () => {
    const event = buildStreamChunkReceivedTriggerEvent({
      selectedModel: trustedWireModelId("gpt-4o-mini"),
      chatParams: {},
      assistantMessageId: buildMessageId("assistant-1"),
      sequence: 1,
      accumulatedContent: '{"a":1',
      accumulatedReasoning: "",
      structuredOutput: { status: "partial", snapshot: { a: 1 }, value: null, closed: [] },
    });

    expect(event.event.stream.structured_output).toEqual({
      status: "partial",
      snapshot: { a: 1 },
      value: null,
      closed: [],
    });
    expect(event.event.stream.content).toBe('{"a":1');
  });

  it("builds stream_finished payload with final status", () => {
    const event = buildStreamFinishedTriggerEvent({
      selectedModel: trustedWireModelId("gpt-4o-mini"),
      chatParams: { temperature: 0.3 },
      chatPromptConfig: null,
      assistantMessageId: buildMessageId("assistant-1"),
      status: "error",
      accumulatedContent: "AB",
      accumulatedReasoning: "RR",
      finishReason: "stop",
      errorMessage: "boom",
      message: null,
    });

    expect(event.event.stream).toEqual({
      status: "error",
      content: "AB",
      reasoning: "RR",
      finish_reason: "stop",
      error_message: "boom",
    });
    expect(event.event.message).toBeNull();
  });

  it("keeps before_stream_start payload behavior unchanged", () => {
    const event = buildBeforeStreamStartTriggerEvent({
      selectedModel: trustedWireModelId("gpt-4o-mini"),
      conversationModel: trustedWireModelId("gpt-4o"),
      chatParams: { temperature: 0.3 },
      chatPromptConfig: null,
      requestMessages: [createUserMessage("hello")],
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: { kind: "chat_input", messageId: null, mode: null },
    });

    expect(event.trigger).toBe("trigger.chat.before_stream_start");
    expect(event.event.request.assistant_message_id).toBe(buildMessageId("assistant-1"));
    expect(event.event.chat).toMatchObject({
      selected_model: "gpt-4o-mini",
      conversation_model: "gpt-4o",
    });
  });

  it("builds session_opened payload with nullable session id", () => {
    const event = buildSessionOpenedEvent({
      session_id: null,
      is_temp_session: true,
      open_reason: "new_temp_chat",
    });

    expect(event).toEqual({
      trigger: "trigger.chat.session_opened",
      event: {
        chat: {
          session_id: null,
          is_temp_session: true,
          open_reason: "new_temp_chat",
        },
      },
    });
  });

  it("builds user_message_submitted payload with source and message context", () => {
    const sessionId = buildSessionId();
    const sourceMessageId = buildMessageId("00000000-0000-4000-8000-000000000011");
    const userMessageId = buildMessageId("00000000-0000-4000-8000-000000000012");
    const parentMessageId = buildMessageId("00000000-0000-4000-8000-000000000013");
    const event = buildUserMessageSubmittedTriggerEvent({
      sessionId,
      isTempSession: false,
      selectedModel: trustedWireModelId("gpt-4o-mini"),
      chatParams: { temperature: 0.3 },
      chatPromptConfig: null,
      source: { kind: "message_edit", messageId: sourceMessageId },
      message: { ...createUserMessage("hello", parentMessageId), id: userMessageId },
    });

    expect(event).toEqual({
      trigger: "trigger.chat.user_message_submitted",
      event: {
        chat: {
          session_id: sessionId,
          is_temp_session: false,
          selected_model: "gpt-4o-mini",
          chat_params: { temperature: 0.3 },
          chat_prompt_config: null,
          source: {
            kind: "message_edit",
            message_id: sourceMessageId,
          },
        },
        message: {
          id: userMessageId,
          role: "user",
          text_content: "hello",
          parts: [{ type: "text", text: "hello" }],
          parent_chat_message_id: parentMessageId,
        },
      },
    });
  });

  it("builds workflow_ui_action payload", () => {
    const workflowId = buildWorkflowId();
    const messageId = buildMessageId();
    const event = buildWorkflowUiActionEvent({
      workflow_id: workflowId,
      interaction_id: trustedWorkflowInteractionId("cta-1"),
      interaction_kind: "action",
      component: "button",
      event_kind: "action_clicked",
      value: "run",
      values: ["a", 1, { ok: true }],
      payload_data: { action: "rewrite_as_checklist" },
      session_id: null,
      message_id: messageId,
      selectedModel: trustedWireModelId("gpt-4o-mini"),
      chatParams: { temperature: 0.5 },
      chatPromptConfig: null,
    });

    expect(event).toEqual({
      trigger: "trigger.chat.workflow_ui_action",
      event: {
        interaction: {
          workflow_id: workflowId,
          interaction_id: "cta-1",
          interaction_kind: "action",
          component: "button",
          event_kind: "action_clicked",
          value: "run",
          values: ["a", 1, { ok: true }],
          payload: { action: "rewrite_as_checklist" },
        },
        chat: {
          selected_model: "gpt-4o-mini",
          chat_params: { temperature: 0.5 },
          chat_prompt_config: null,
          session_id: null,
          message_id: messageId,
        },
        request: {
          messages: [],
        },
      },
    });
  });

  it("WHEN_FIELD_SPECS covers all paths emitted by buildStreamFinishedTriggerEvent", () => {
    // Flatten object keys recursively. Arrays and null are treated as leaves so that
    // empty arrays / null sub-objects still surface their parent key.
    const flattenPaths = (obj: Record<string, unknown>, prefix = ""): string[] =>
      Object.entries(obj).flatMap(([key, val]) => {
        const path = prefix ? `${prefix}.${key}` : key;
        if (val !== null && typeof val === "object" && !Array.isArray(val) && Object.keys(val).length > 0) {
          return flattenPaths(assertJsonObject(val, path), path);
        }
        return [path];
      });

    // Provide a non-null telemetry so generation sub-keys are present in the output
    const telemetry = {
      generation: {
        time_to_first_token_ms: buildDurationMilliseconds(100),
        generation_duration_ms: buildDurationMilliseconds(500),
        tokens_used: buildTokenCount(42),
      },
      parts: {},
      transitions: [],
    };

    const event = buildStreamFinishedTriggerEvent({
      selectedModel: trustedWireModelId("gpt-4o-mini"),
      chatParams: { temperature: 0.5 },
      chatPromptConfig: null,
      assistantMessageId: buildMessageId("a1"),
      status: "finished",
      accumulatedContent: "hello",
      accumulatedReasoning: "",
      finishReason: "stop",
      requestMessages: [createUserMessage("hi")],
      message: { id: buildMessageId("m1"), role: "assistant", text_content: "hello", parts: [] },
      telemetry: telemetry,
    });

    const actualPaths = flattenPaths(assertJsonObject(event.event, "event"));

    // Strip "event." prefix from spec paths
    const specPaths = WHEN_FIELD_SPECS_BY_TRIGGER[WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_FINISHED].map((s) =>
      s.path.replace(/^event\./, ""),
    );

    // telemetry.parts / telemetry.transitions use dynamic dict keys and are intentionally excluded from specs
    const INTENTIONALLY_EXCLUDED = ["telemetry.parts", "telemetry.transitions"];
    const filteredActual = actualPaths.filter((p) => !INTENTIONALLY_EXCLUDED.some((ex) => p.startsWith(ex)));

    // Normalise [n] indexed spec paths to their array parent for matching
    const normalise = (p: string) => p.replace(/\[n\].*$/, "").replace(/\.$/, "");

    // Every actual path must be covered by some spec path
    for (const ap of filteredActual) {
      const covered = specPaths.some((sp) => {
        const norm = normalise(sp);
        return sp === ap || norm === ap || ap.startsWith(`${norm}.`);
      });
      expect(covered, `actual path "${ap}" is not covered by any WHEN_FIELD_SPEC`).toBe(true);
    }

    // Every spec path must correspond to something in the actual output
    for (const sp of specPaths) {
      const norm = normalise(sp);
      const covered = filteredActual.some((ap) => sp === ap || ap === norm || ap.startsWith(`${norm}.`));
      expect(covered, `spec path "${sp}" has no match in actual event output`).toBe(true);
    }
  });

  it("includes requestMessages in workflow_ui_action payload", () => {
    const workflowId = buildWorkflowId("00000000-0000-4000-8000-000000000014");
    const sessionId = buildSessionId("00000000-0000-4000-8000-000000000015");
    const event = buildWorkflowUiActionEvent({
      workflow_id: workflowId,
      interaction_id: trustedWorkflowInteractionId("i1"),
      interaction_kind: "action",
      component: "button",
      event_kind: "action_clicked",
      session_id: sessionId,
      selectedModel: trustedWireModelId("gpt-4o-mini"),
      chatParams: {},
      requestMessages: [createUserMessage("hello"), createUserMessage("hi")],
    });

    expect(event.event.request.messages).toEqual([
      { role: "user", text_content: "hello", parts: [{ type: "text", text: "hello" }] },
      { role: "user", text_content: "hi", parts: [{ type: "text", text: "hi" }] },
    ]);
  });

  describe("rejects a null selectedModel instead of emitting it on the wire", () => {
    // event.chat.selected_model is declared as a non-nullable "string" in WHEN_FIELD_SPECS_BY_TRIGGER
    // for every trigger below; a null selectedModel must never reach the wire payload.
    it("buildBeforeStreamStartTriggerEvent", () => {
      expect(() =>
        buildBeforeStreamStartTriggerEvent({
          selectedModel: null,
          conversationModel: trustedWireModelId("gpt-4o-mini"),
          chatParams: {},
          requestMessages: [],
          assistantMessageId: buildMessageId("assistant-1"),
          requestSource: { kind: "chat_input", messageId: null, mode: null },
        }),
      ).toThrow(/selectedModel/);
    });

    it("buildStreamChunkReceivedTriggerEvent", () => {
      expect(() =>
        buildStreamChunkReceivedTriggerEvent({
          selectedModel: null,
          chatParams: {},
          assistantMessageId: buildMessageId("assistant-1"),
          sequence: 1,
          accumulatedContent: "",
          accumulatedReasoning: "",
        }),
      ).toThrow(/selectedModel/);
    });

    it("buildStreamFinishedTriggerEvent", () => {
      expect(() =>
        buildStreamFinishedTriggerEvent({
          selectedModel: null,
          chatParams: {},
          assistantMessageId: buildMessageId("assistant-1"),
          status: "finished",
          accumulatedContent: "",
          accumulatedReasoning: "",
          message: null,
        }),
      ).toThrow(/selectedModel/);
    });

    it("buildWorkflowUiActionEvent", () => {
      expect(() =>
        buildWorkflowUiActionEvent({
          workflow_id: buildWorkflowId(),
          interaction_id: trustedWorkflowInteractionId("cta-1"),
          interaction_kind: "action",
          component: "button",
          event_kind: "action_clicked",
          session_id: null,
          selectedModel: null,
          chatParams: {},
        }),
      ).toThrow(/selectedModel/);
    });

    it("buildUserMessageSubmittedTriggerEvent", () => {
      expect(() =>
        buildUserMessageSubmittedTriggerEvent({
          sessionId: null,
          isTempSession: true,
          selectedModel: null,
          chatParams: {},
          source: { kind: "chat_input" },
          message: createUserMessage("hi"),
        }),
      ).toThrow(/selectedModel/);
    });
  });
});
