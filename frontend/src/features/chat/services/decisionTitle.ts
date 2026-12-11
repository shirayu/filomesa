import { findDecisionInput } from "@/features/chat/decision/decisionMessagePolicy";
import { serializeDecisionState } from "@/features/chat/decision/decisionSummary";
import type { Message } from "@/types/chat";
import { normalizeTitleCandidate } from "./titleCandidate";

/**
 * Deterministic title for a Decision conversation, from the first stored Decision input: its trimmed state,
 * else its first question text. Returns null when the messages hold no Decision input or it has no usable text.
 * No model is involved, so callers must not resolve a title model or lease one for this path.
 */
export const deriveDecisionTitle = (messages: readonly Message[]): string | null => {
  for (const message of messages) {
    const input = findDecisionInput(message);
    if (!input) continue;
    const state = serializeDecisionState(input.state).trim();
    if (state) return normalizeTitleCandidate(state);
    const firstQuestion = Object.values(input.questions)[0];
    return firstQuestion ? normalizeTitleCandidate(firstQuestion.instructions) : null;
  }
  return null;
};
