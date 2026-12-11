import { describe, expect, it } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { DecisionInputPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { deriveDecisionTitle } from "./decisionTitle";

const decisionMessage = (state: DecisionInputPart["state"], instructions: string[]): Message => ({
  id: buildMessageId("decision-input"),
  role: "user",
  parts: [
    {
      type: "decision_input",
      model: trustedWireModelId("llama/decider"),
      state,
      questions: Object.fromEntries(
        instructions.map((text, index) => [`q${index + 1}`, { type: "noul", instructions: text }]),
      ),
    },
  ],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2026-02-20T00:00:00Z",
});

describe("deriveDecisionTitle", () => {
  it("uses the trimmed state of the first Decision input", () => {
    expect(deriveDecisionTitle([decisionMessage("  The ticket is open.  \n", ["Is it urgent?"])])).toBe(
      "The ticket is open.",
    );
  });

  it("falls back to the first question when the state is blank", () => {
    expect(deriveDecisionTitle([decisionMessage("   ", [" Is it urgent? ", "Is it old?"])])).toBe("Is it urgent?");
  });

  it("uses the stored normalized string for a JSON state", () => {
    expect(deriveDecisionTitle([decisionMessage('{"a":[1,true],"b":2}', ["Is it urgent?"])])).toBe(
      '{"a":[1,true],"b":2}',
    );
  });

  it("applies the existing normalization and maximum length", () => {
    expect(deriveDecisionTitle([decisionMessage('- "Quoted state"', ["q"])])).toBe("Quoted state");
    const title = deriveDecisionTitle([decisionMessage("x".repeat(600), ["q"])]);
    expect(title).toBe(`${"x".repeat(497)}...`);
  });

  it("uses the first Decision input and ignores ordinary chat", () => {
    const chat = createTestMessage({ id: "chat", role: "user", text: "hello" });
    expect(deriveDecisionTitle([chat])).toBeNull();
    expect(deriveDecisionTitle([chat, decisionMessage("first", ["q"]), decisionMessage("second", ["q"])])).toBe(
      "first",
    );
  });
});
