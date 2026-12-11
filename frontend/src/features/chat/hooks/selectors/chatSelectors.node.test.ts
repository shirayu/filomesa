import { describe, expect, it } from "vitest";
import { buildMessageId, buildPartId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { parseMessageId } from "@/types/semantic-types.gen";
import { overlayStreamBuffers, type StreamBuffer } from "./chatSelectors";

const assistantMessageId = parseMessageId("00000000-0000-4000-8000-000000000001");

const createAssistantMessage = (): Message => ({
  id: assistantMessageId,
  role: "assistant",
  parts: [{ id: buildPartId("old-answer-part"), type: "text", text: "" }],
  parent_chat_message_id: buildMessageId("user-1"),
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  created_at: "2026-07-05T00:00:00Z",
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
});

describe("overlayStreamBuffers", () => {
  it("preserves stream part ids in projected parts", () => {
    const buffer: StreamBuffer = {
      content: "answer",
      reasoningText: "plan",
      answerPartId: buildPartId("answer-part"),
      reasoningPartId: buildPartId("reasoning-part"),
      partTelemetry: new Map(),
      transitionTelemetry: [],
    };

    const [projected] = overlayStreamBuffers([createAssistantMessage()], new Map([[assistantMessageId, buffer]]));

    expect(projected?.parts).toEqual([
      { type: "text", text: "answer", id: buildPartId("answer-part") },
      { type: "reasoning", thinking: "plan", id: buildPartId("reasoning-part") },
    ]);
  });
});
