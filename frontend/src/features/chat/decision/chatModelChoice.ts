import type { Message } from "@/types/chat";
import type { WireModelId } from "@/types/semantic-types.gen";
import { findDecisionInput, isDecisionMessage } from "./decisionMessagePolicy";

/** What the composer is for. The loaded message parts decide it; models and list previews never do. */
export const COMPOSER_KIND = {
  CHAT: "chat",
  DECISION: "decision",
} as const;
export type ComposerKind = (typeof COMPOSER_KIND)[keyof typeof COMPOSER_KIND];

/** `null` means the session has no content, so no kind is implied. */
export const classifyLoadedContent = (messages: readonly Message[]): ComposerKind | null => {
  if (messages.length === 0) return null;
  return messages.some(isDecisionMessage) ? COMPOSER_KIND.DECISION : COMPOSER_KIND.CHAT;
};

/**
 * Model of the last Decision input in the branch's root-to-tail order. Timestamps, siblings and
 * session-wide latest messages never choose it, and an input-only tail counts.
 */
export const lastDecisionInputModel = (branch: readonly Message[]): WireModelId | null => {
  for (const message of [...branch].reverse()) {
    const input = findDecisionInput(message);
    if (input) return input.model;
  }
  return null;
};

/** An append to the same branch keeps the draft model; a switch, deletion or first load does not. */
export const isBranchExtension = (previous: readonly string[], next: readonly string[]): boolean =>
  previous.length > 0 && next.length >= previous.length && previous.every((id, index) => next[index] === id);
