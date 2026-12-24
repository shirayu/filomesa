import { describe, expect, it } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { FINISH_REASON } from "@/types/api/contracts.gen";
import type { FinishReason } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { resolveMessageFinishNotice } from "./messageFinishNotice";

const createAssistant = (overrides: Partial<Message> = {}): Message => ({
  id: buildMessageId("message-id"),
  role: "assistant",
  parts: [{ type: "text", text: "answer" }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2026-02-20T00:00:00Z",
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
  isStreaming: false,
  ...overrides,
});

const withFinishReason = (finish_reason: FinishReason | null, overrides: Partial<Message> = {}): Message =>
  createAssistant({ generation_result: { finish_reason }, ...overrides });

describe("resolveMessageFinishNotice", () => {
  it("reports a token-limit cut-off for length", () => {
    expect(resolveMessageFinishNotice(withFinishReason(FINISH_REASON.LENGTH))).toBe("length");
  });

  it("reports a filter stop for content_filter", () => {
    expect(resolveMessageFinishNotice(withFinishReason(FINISH_REASON.CONTENT_FILTER))).toBe("content_filter");
  });

  it("keeps the length notice when a length stop produced no text", () => {
    expect(
      resolveMessageFinishNotice(withFinishReason(FINISH_REASON.LENGTH, { parts: [{ type: "text", text: "" }] })),
    ).toBe("length");
  });

  it("reports an empty response when text and reasoning are blank", () => {
    const message = withFinishReason(FINISH_REASON.STOP, {
      parts: [
        { type: "reasoning", thinking: "  " },
        { type: "text", text: "  " },
      ],
    });
    expect(resolveMessageFinishNotice(message)).toBe("empty");
  });

  it("reports an empty response when the finish reason is unknown", () => {
    expect(resolveMessageFinishNotice(withFinishReason(null, { parts: [{ type: "text", text: "" }] }))).toBe("empty");
  });

  it("stays silent for a normal stop", () => {
    expect(resolveMessageFinishNotice(withFinishReason(FINISH_REASON.STOP))).toBeNull();
  });

  it("stays silent for an aborted empty response", () => {
    expect(
      resolveMessageFinishNotice(withFinishReason(FINISH_REASON.ABORTED, { parts: [{ type: "text", text: "" }] })),
    ).toBeNull();
  });

  it.each([
    { finish_reason: null, text: "" },
    { finish_reason: FINISH_REASON.ABORTED, text: "partial" },
    { finish_reason: FINISH_REASON.LENGTH, text: "partial" },
  ])("reports a recorded failure over finish reason $finish_reason", ({ finish_reason, text }) => {
    const message = createAssistant({
      parts: [{ type: "text", text }],
      generation_result: { finish_reason, failure: { source: "server_observed" } },
    });
    expect(resolveMessageFinishNotice(message)).toBe("failed");
  });

  it("stays silent while streaming", () => {
    expect(
      resolveMessageFinishNotice(
        withFinishReason(FINISH_REASON.LENGTH, { isStreaming: true, parts: [{ type: "text", text: "" }] }),
      ),
    ).toBeNull();
  });

  it("stays silent for non-assistant messages", () => {
    expect(resolveMessageFinishNotice(withFinishReason(FINISH_REASON.LENGTH, { role: "user" }))).toBeNull();
  });

  it("does not treat a message with only reasoning text as empty", () => {
    const message = withFinishReason(FINISH_REASON.STOP, {
      parts: [
        { type: "reasoning", thinking: "thought" },
        { type: "text", text: "" },
      ],
    });
    expect(resolveMessageFinishNotice(message)).toBeNull();
  });
});
