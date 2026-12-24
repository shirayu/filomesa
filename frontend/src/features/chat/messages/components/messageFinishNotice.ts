import { FINISH_REASON, MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { GENERATION_OUTCOME, resolveGenerationOutcome } from "../generationOutcome";

export const MESSAGE_FINISH_NOTICE = {
  LENGTH: "length",
  CONTENT_FILTER: "content_filter",
  EMPTY: "empty",
  FAILED: "failed",
} as const;

export type MessageFinishNotice = (typeof MESSAGE_FINISH_NOTICE)[keyof typeof MESSAGE_FINISH_NOTICE];

const hasVisibleContent = (message: Message): boolean =>
  message.parts.some((part) => {
    if (part.type === "text") return "text" in part && typeof part.text === "string" && part.text.trim().length > 0;
    if (part.type === "reasoning") {
      return "thinking" in part && typeof part.thinking === "string" && part.thinking.trim().length > 0;
    }
    return true;
  });

/**
 * Derives the notice for a finished assistant message from its persisted data only, so a message
 * that just finished streaming and the same message reloaded from storage resolve identically.
 */
export const resolveMessageFinishNotice = (message: Message): MessageFinishNotice | null => {
  if (message.role !== MESSAGE_ROLE.ASSISTANT || message.isStreaming) return null;
  const outcome = resolveGenerationOutcome(message);
  if (outcome === GENERATION_OUTCOME.FAILED) return MESSAGE_FINISH_NOTICE.FAILED;
  if (outcome === GENERATION_OUTCOME.INTERRUPTED) return null;
  const finishReason = message.generation_result?.finish_reason;
  if (finishReason === FINISH_REASON.LENGTH) return MESSAGE_FINISH_NOTICE.LENGTH;
  if (finishReason === FINISH_REASON.CONTENT_FILTER) return MESSAGE_FINISH_NOTICE.CONTENT_FILTER;
  return hasVisibleContent(message) ? null : MESSAGE_FINISH_NOTICE.EMPTY;
};
