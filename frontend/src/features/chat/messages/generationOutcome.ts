import { FINISH_REASON, MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";

export const GENERATION_OUTCOME = {
  FAILED: "failed",
  INTERRUPTED: "interrupted",
} as const;

export type GenerationOutcome = (typeof GENERATION_OUTCOME)[keyof typeof GENERATION_OUTCOME];

/**
 * How a finished answer fell short of completion, from its persisted record only, so a message that
 * just finished streaming and the same message reloaded resolve identically. A failure wins over an
 * abort because it carries the diagnosis.
 */
export const resolveGenerationOutcome = (message: Message): GenerationOutcome | null => {
  if (message.role !== MESSAGE_ROLE.ASSISTANT || message.isStreaming) return null;
  if (message.generation_result?.failure) return GENERATION_OUTCOME.FAILED;
  if (message.generation_result?.finish_reason === FINISH_REASON.ABORTED) return GENERATION_OUTCOME.INTERRUPTED;
  return null;
};
