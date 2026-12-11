import { describe, expect, it, vi } from "vitest";
import type { MessageActionCommands } from "@/features/chat/messages/actions/MessageActionCommands.types";
import { buildMessageId, buildTokenCount } from "@/test/utils/semantic-type-builders";
import type { DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { decisionCopyText, isDecisionMessage, resolveMessageActionsForDecision } from "./decisionMessagePolicy";

const model = trustedWireModelId("llama/decider");

const input: DecisionInputPart = {
  type: "decision_input",
  model,
  state: "The ticket is open.",
  questions: { q1: { type: "noul", instructions: "Is it urgent?" } },
};
const output: DecisionOutputPart = {
  type: "decision_output",
  model,
  answers: { q1: { type: "noul", noul: 0.5 } },
  usage: { input_tokens: buildTokenCount(1), output_tokens: buildTokenCount(0) },
};

const message = (role: Message["role"], parts: Message["parts"]): Message => ({
  id: buildMessageId("m"),
  role,
  parts,
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2026-02-20T00:00:00Z",
});

const allActions = (): MessageActionCommands => ({
  onCopyMessage: vi.fn(),
  onRegenerate: vi.fn(),
  onContinue: vi.fn(),
  onResendUserMessage: vi.fn(),
  onReuseDecisionInput: vi.fn(),
  onDeleteMessage: vi.fn(),
  onDeleteMessageWithSiblings: vi.fn(),
});

describe("resolveMessageActionsForDecision", () => {
  it("keeps only copy, delete and the dedicated reuse on a Decision request", () => {
    const actions = allActions();

    const resolved = resolveMessageActionsForDecision(message("user", [input]), actions);

    expect(Object.keys(resolved).sort()).toEqual(
      ["onCopyMessage", "onDeleteMessage", "onDeleteMessageWithSiblings", "onReuseDecisionInput"].sort(),
    );
    expect(resolved.onReuseDecisionInput).toBe(actions.onReuseDecisionInput);
  });

  it("offers no reuse on a Decision result and no generic generation actions", () => {
    const resolved = resolveMessageActionsForDecision(message("assistant", [output]), allActions());

    expect(Object.keys(resolved).sort()).toEqual(["onCopyMessage", "onDeleteMessage", "onDeleteMessageWithSiblings"]);
  });

  it("removes only the reuse from ordinary messages", () => {
    const actions = allActions();

    const resolved = resolveMessageActionsForDecision(message("user", [{ type: "text", text: "hi" }]), actions);

    expect(resolved).toEqual({ ...actions, onReuseDecisionInput: undefined });
    expect("onReuseDecisionInput" in resolved).toBe(false);
  });
});

describe("Decision message helpers", () => {
  it("recognises messages carrying either Decision part", () => {
    expect(isDecisionMessage(message("user", [input]))).toBe(true);
    expect(isDecisionMessage(message("assistant", [output]))).toBe(true);
    expect(isDecisionMessage(message("user", [{ type: "text", text: "hi" }]))).toBe(false);
  });

  it("copies the deterministic summary instead of an empty string", () => {
    expect(decisionCopyText(message("user", [input]))).toBe(
      [
        "Decision request to model llama/decider.",
        "State: The ticket is open.",
        "Questions:",
        "- q1 [yes/no judgement]: Is it urgent?",
      ].join("\n"),
    );
    expect(decisionCopyText(message("user", [{ type: "text", text: "hi" }]))).toBeNull();
  });
});
