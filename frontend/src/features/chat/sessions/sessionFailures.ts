import type { GenerationFailure } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { GENERATION_OUTCOME, resolveGenerationOutcome } from "../messages/generationOutcome";

interface SessionFailures {
  count: number;
  latest: { failure: GenerationFailure; createdAt: string | null } | null;
}

const createdAtMs = (message: Message): number => (message.created_at ? Date.parse(message.created_at) : 0);

/** Failed answers on every branch; a retried failure leaves the visible branch but stays part of the session. */
export const summarizeSessionFailures = (messages: readonly Message[]): SessionFailures => {
  const failed = messages.filter((message) => resolveGenerationOutcome(message) === GENERATION_OUTCOME.FAILED);
  const latest = failed.reduce<Message | null>(
    (current, message) => (current && createdAtMs(current) > createdAtMs(message) ? current : message),
    null,
  );
  const failure = latest?.generation_result?.failure;
  return {
    count: failed.length,
    latest: failure ? { failure, createdAt: latest?.created_at ?? null } : null,
  };
};
