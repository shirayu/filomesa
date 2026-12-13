import { v4 as uuidv4 } from "uuid";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { processStreamChunk } from "./chatStream";

const validPersistenceEvidence = () => ({
  mutation_id: "send_assistant_message",
  persisted_step_kind: "assistant_message_persist",
  conflict_policy: "retry_noop",
  source: "stream_metadata",
  caller_kind: "chat_stream_send_api",
  session_id: uuidv4(),
  session_revision: 1,
  replayed: false,
});

describe("processStreamChunk", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(console, "warn").mockImplementation(() => {});
  });

  it("extracts content from valid chunk", () => {
    const chunk = {
      choices: [{ delta: { content: "Hello world" } }],
    };

    const result = processStreamChunk(chunk);
    expect(result).toEqual({ content: "Hello world", reasoningContent: null });
  });

  it.each([
    ["chunk without content", { choices: [{ delta: {} }] }],
    ["empty choices", { choices: [] }],
    ["invalid chunk", "invalid"],
    ["null chunk", null],
  ])("returns null content for %s", (_label, chunk) => {
    const result = processStreamChunk(chunk);
    expect(result).toEqual({ content: null, reasoningContent: null });
  });

  it("extracts reasoning content from reasoning-only chunk", () => {
    const chunk = {
      choices: [{ delta: { reasoning_content: "thinking step" } }],
    };

    const result = processStreamChunk(chunk);
    expect(result).toEqual({ content: null, reasoningContent: "thinking step" });
  });

  it("extracts model-loading progress without treating it as provider content", () => {
    const chunk = {
      type: "model_loading",
      queue_position: 2,
    };

    expect(processStreamChunk(chunk)).toEqual({
      content: null,
      reasoningContent: null,
      modelLoading: chunk,
    });
  });

  it("accepts a model-loading event before queue position is known", () => {
    expect(processStreamChunk({ type: "model_loading", queue_position: null })).toEqual({
      content: null,
      reasoningContent: null,
      modelLoading: { type: "model_loading", queue_position: null },
    });
  });

  it("rejects malformed model-loading progress frames", () => {
    expect(processStreamChunk({ type: "model_loading", queue_position: -1 })).toEqual({
      content: null,
      reasoningContent: null,
    });
  });

  it("extracts content and reasoning independently from mixed chunk", () => {
    const chunk = {
      choices: [{ delta: { content: "Answer", reasoning_content: "Plan" } }],
    };

    const result = processStreamChunk(chunk);
    expect(result).toEqual({
      content: "Answer",
      reasoningContent: "Plan",
    });
  });

  it("does not infer generation records from provider content chunks", () => {
    const chunk = {
      choices: [{ delta: { content: "test" } }],
      model: "gpt-4",
      usage: {
        prompt_tokens: 10,
        completion_tokens: 5,
        total_tokens: 15,
      },
    };

    const result = processStreamChunk(chunk);
    expect(result).toEqual({
      content: "test",
      reasoningContent: null,
    });
  });

  it("extracts generation records from metadata chunks", () => {
    const chunk = {
      type: "metadata",
      generation_request: { model: "gpt-4" },
      generation_result: {
        token_usage: {
          prompt_tokens: 10,
          completion_tokens: 5,
          total_tokens: 15,
        },
      },
      generation_telemetry: { time_to_first_token_ms: 320 },
    };

    expect(processStreamChunk(chunk)).toEqual({
      content: null,
      reasoningContent: null,
      generation_request: { model: "gpt-4" },
      generation_result: {
        token_usage: {
          prompt_tokens: 10,
          completion_tokens: 5,
          total_tokens: 15,
        },
      },
      generation_telemetry: { time_to_first_token_ms: 320 },
    });
  });

  it("accepts persistence evidence from an existing-session retry", () => {
    const sessionId = uuidv4();
    const userMessageId = uuidv4();
    const assistantMessageId = uuidv4();
    const evidence = (source: string, mutationId: string, step: string, messageId: string) => ({
      caller_kind: "chat_stream_send_api",
      conflict_policy: "retry_noop",
      message_id: messageId,
      mutation_id: mutationId,
      persisted_step_kind: step,
      replayed: false,
      session_id: sessionId,
      session_revision: step === "user_message_persist" ? 2 : 3,
      source,
    });

    expect(
      processStreamChunk({
        type: "metadata",
        evidence_by_step: {
          assistant_message_persist: evidence(
            "stream_metadata",
            "send_assistant_message",
            "assistant_message_persist",
            assistantMessageId,
          ),
          user_message_persist: evidence(
            "existing_session_retry",
            "send_user_message",
            "user_message_persist",
            userMessageId,
          ),
        },
      }),
    ).toMatchObject({
      evidence_by_step: {
        assistant_message_persist: { message_id: assistantMessageId },
        user_message_persist: { message_id: userMessageId },
      },
    });
  });

  it("accepts persisted chat messages with offset timestamps", () => {
    const sessionId = uuidv4();
    const userMessageId = uuidv4();
    const assistantMessageId = uuidv4();

    expect(
      processStreamChunk({
        type: "metadata",
        persisted_chat_message: {
          id: assistantMessageId,
          role: "assistant",
          parts: [{ id: uuidv4(), type: "text", text: "answer" }],
          session_id: sessionId,
          user_id: uuidv4(),
          parent_chat_message_id: userMessageId,
          created_at: "2026-08-02T02:17:32.694763+00:00",
        },
      }),
    ).toMatchObject({
      persisted_chat_message: {
        id: assistantMessageId,
        created_at: "2026-08-02T02:17:32.694Z",
      },
    });
  });

  it("extracts the public durable control frame without treating it as content", () => {
    const controlFrame = {
      action_id: uuidv4(),
      request_correlation_id: uuidv4(),
      assistant_message_id: uuidv4(),
      action_kind: "regenerate",
    };

    expect(processStreamChunk(controlFrame)).toEqual({
      content: null,
      reasoningContent: null,
      control_frame: controlFrame,
    });
  });

  it.each([
    ["an invalid session revision", { type: "metadata", session_revision: 0 }],
    ["an invalid persisted message identifier", { type: "metadata", persisted_message: { id: "not-a-uuid" } }],
    [
      "an invalid persistence evidence vocabulary",
      { type: "metadata", persistence_evidence: { mutation_id: "unknown" } },
    ],
  ])("fails closed for metadata with %s", (_reason, chunk) => {
    expect(processStreamChunk(chunk)).toEqual({ content: null, reasoningContent: null });
  });

  it.each([
    ["an invalid semantic field", { type: "metadata", session_revision: 0 }],
    ["an unknown field", { type: "metadata", unexpected: true }],
  ])("does not reinterpret metadata with %s as provider content", (_reason, metadata) => {
    expect(
      processStreamChunk({
        ...metadata,
        choices: [{ delta: { content: "must-not-accept", reasoning_content: "must-not-accept" } }],
      }),
    ).toEqual({ content: null, reasoningContent: null });
  });

  it.each([
    ["persisted message", { persisted_message: { id: uuidv4(), unexpected: true } }],
    ["persistence evidence", { persistence_evidence: { ...validPersistenceEvidence(), unexpected: true } }],
    [
      "evidence by step",
      {
        evidence_by_step: {
          assistant_message_persist: { ...validPersistenceEvidence(), unexpected: true },
        },
      },
    ],
  ])("fails closed for metadata with an unknown nested %s field", (_route, metadata) => {
    expect(processStreamChunk({ type: "metadata", ...metadata })).toEqual({ content: null, reasoningContent: null });
  });

  it.each([
    [
      "an invalid action identifier",
      {
        action_id: "not-a-uuid",
        request_correlation_id: uuidv4(),
        assistant_message_id: uuidv4(),
        action_kind: "regenerate",
      },
    ],
    [
      "an unknown action kind",
      { action_id: uuidv4(), request_correlation_id: uuidv4(), assistant_message_id: uuidv4(), action_kind: "unknown" },
    ],
  ])("fails closed for a control frame with %s", (_reason, chunk) => {
    expect(processStreamChunk(chunk)).toEqual({ content: null, reasoningContent: null });
  });

  it.each([
    [
      "an invalid action identifier",
      {
        action_id: "not-a-uuid",
        request_correlation_id: uuidv4(),
        assistant_message_id: uuidv4(),
        action_kind: "regenerate",
      },
    ],
    ["a partial control frame", { action_id: uuidv4() }],
  ])("does not reinterpret a control frame with %s as provider content", (_reason, controlFrame) => {
    expect(
      processStreamChunk({
        ...controlFrame,
        choices: [{ delta: { content: "must-not-accept", reasoning_content: "must-not-accept" } }],
      }),
    ).toEqual({ content: null, reasoningContent: null });
  });
});
