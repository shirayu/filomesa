import { isStructuredResponseFormat } from "@/features/chat/parameters/structuredOutput/structuredOutput";
import { FINISH_REASON, MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";

export const STRUCTURED_OUTPUT_DISPLAY_KIND = {
  FORMATTED: "formatted",
  UNPARSEABLE: "unparseable",
} as const;

export type StructuredOutputDisplay =
  | { kind: typeof STRUCTURED_OUTPUT_DISPLAY_KIND.FORMATTED; formattedText: string }
  | { kind: typeof STRUCTURED_OUTPUT_DISPLAY_KIND.UNPARSEABLE };

/** Larger bodies are shown as raw text; formatting them would only add main-thread cost. */
export const STRUCTURED_OUTPUT_FORMAT_MAX_CHARS = 200_000;

const INCOMPLETE_FINISH_REASONS: ReadonlySet<string> = new Set([
  FINISH_REASON.LENGTH,
  FINISH_REASON.ABORTED,
  FINISH_REASON.CONTENT_FILTER,
]);

/**
 * Derives the structured-output display of a finished assistant message from its persisted data
 * only (generation record and raw text), so a message that just finished streaming and the same
 * message reloaded resolve identically. Returns null when the message is not a structured
 * generation, is still streaming, or is over the size limit. An empty or whitespace-only
 * finished body is reported as unparseable. The raw text stays canonical; the formatted text is
 * display-only and never claims schema conformance.
 */
export const resolveStructuredOutputDisplay = (message: Message, rawText: string): StructuredOutputDisplay | null => {
  if (message.role !== MESSAGE_ROLE.ASSISTANT || message.isStreaming) return null;
  if (!isStructuredResponseFormat(message.generation_request?.chat_params?.response_format)) return null;
  if (rawText.length > STRUCTURED_OUTPUT_FORMAT_MAX_CHARS) return null;

  const finishReason = message.generation_result?.finish_reason;
  if (finishReason !== undefined && finishReason !== null && INCOMPLETE_FINISH_REASONS.has(finishReason)) {
    return { kind: STRUCTURED_OUTPUT_DISPLAY_KIND.UNPARSEABLE };
  }
  try {
    const value: unknown = JSON.parse(rawText);
    return { kind: STRUCTURED_OUTPUT_DISPLAY_KIND.FORMATTED, formattedText: JSON.stringify(value, null, 2) };
  } catch {
    return { kind: STRUCTURED_OUTPUT_DISPLAY_KIND.UNPARSEABLE };
  }
};

/**
 * Wraps text in a `json` fence long enough that backtick runs inside JSON string values cannot
 * close it, so the content always renders as a code block and never as Markdown.
 */
export const toJsonCodeFence = (text: string): string => {
  let longestRun = 0;
  let currentRun = 0;
  for (const char of text) {
    currentRun = char === "`" ? currentRun + 1 : 0;
    longestRun = Math.max(longestRun, currentRun);
  }
  const fence = "`".repeat(Math.max(3, longestRun + 1));
  return `${fence}json\n${text}\n${fence}`;
};
