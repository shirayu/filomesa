import {
  isStructuredResponseFormat,
  STRUCTURED_OUTPUT_MODE,
} from "@/features/chat/parameters/structuredOutput/structuredOutput";
import { createStructuredOutputParser } from "@/features/chat/structuredOutput/incrementalJsonParser";
import {
  STRUCTURED_OUTPUT_PARSE_STATUS,
  type StructuredOutputParseResult,
  type StructuredOutputParser,
} from "@/features/chat/structuredOutput/incrementalJsonTypes";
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

  if (message.generation_result?.failure) return { kind: STRUCTURED_OUTPUT_DISPLAY_KIND.UNPARSEABLE };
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
 * The JSON Schema recorded with the generation, formatted for display. Null for `json_object`,
 * which has no schema, and for a `json_schema` record without a schema body.
 */
export const resolveStructuredOutputSchemaText = (message: Message): string | null => {
  const responseFormat = message.generation_request?.chat_params?.response_format;
  if (responseFormat?.type !== STRUCTURED_OUTPUT_MODE.JSON_SCHEMA) return null;
  const { schema } = responseFormat.json_schema;
  return schema === undefined ? null : JSON.stringify(schema, null, 2);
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

/** True while an assistant message with a JSON-constrained generation record is still streaming. */
export const isStructuredOutputStreaming = (message: Message): boolean =>
  message.role === MESSAGE_ROLE.ASSISTANT &&
  message.isStreaming === true &&
  isStructuredResponseFormat(message.generation_request?.chat_params?.response_format);

/**
 * Provisional view of a streaming structured generation. It is derived from the raw text
 * so far and never written back; once streaming ends the finished-message display takes over
 * (a Stop / EOF / length-cut body is reported as unparseable with its raw text, not as the
 * provisional structure).
 */
export type StructuredOutputStreamProjection =
  { kind: "provisional"; formattedText: string } | { kind: "invalid" } | { kind: "none" };

const NO_PROJECTION: StructuredOutputStreamProjection = { kind: "none" };

export type StructuredOutputStreamProjector = {
  /** Accepts the full raw text so far; only the appended suffix is fed to the parser. */
  project: (rawText: string) => StructuredOutputStreamProjection;
};

const toStreamProjection = (result: StructuredOutputParseResult): StructuredOutputStreamProjection => {
  switch (result.status) {
    case STRUCTURED_OUTPUT_PARSE_STATUS.INVALID:
      return { kind: "invalid" };
    case STRUCTURED_OUTPUT_PARSE_STATUS.COMPLETE:
      return { kind: "provisional", formattedText: JSON.stringify(result.value, null, 2) };
    case STRUCTURED_OUTPUT_PARSE_STATUS.PARTIAL:
      return result.snapshot === undefined
        ? NO_PROJECTION
        : { kind: "provisional", formattedText: JSON.stringify(result.snapshot, null, 2) };
    default:
      return NO_PROJECTION;
  }
};

/**
 * Stateful projector for one generation. Text that does not extend the previously consumed
 * text (a regenerated body) restarts the parser, so each delta is parsed once per generation.
 * Beyond the size limit the projection stops and the raw text alone is shown.
 */
export const createStructuredOutputStreamProjector = (): StructuredOutputStreamProjector => {
  let parser: StructuredOutputParser = createStructuredOutputParser();
  let consumed = "";
  let last: StructuredOutputStreamProjection = NO_PROJECTION;
  return {
    project: (rawText) => {
      if (rawText.length > STRUCTURED_OUTPUT_FORMAT_MAX_CHARS) return NO_PROJECTION;
      if (rawText === consumed) return last;
      if (!rawText.startsWith(consumed)) {
        parser = createStructuredOutputParser();
        consumed = "";
      }
      const result = parser.push(rawText.slice(consumed.length));
      consumed = rawText;
      last = toStreamProjection(result);
      return last;
    },
  };
};
