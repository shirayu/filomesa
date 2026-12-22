import { toJsonValue } from "@/features/chat/automation/events.payload";
import type { StreamStructuredOutputClosedValue, StreamStructuredOutputProjection } from "@/types/workflow/types.gen";
import { createStructuredOutputParser } from "./incrementalJsonParser";
import {
  STRUCTURED_OUTPUT_PARSE_STATUS,
  type StructuredOutputParseResult,
  type StructuredOutputParser,
} from "./incrementalJsonTypes";

/** Larger bodies are not parsed for the workflow payload; consumers fall back to raw `content`. */
export const STREAM_PROJECTION_MAX_CHARS = 200_000;

export type StreamStructuredOutputProjector = {
  /**
   * Accepts the full raw text so far and returns the cumulative parser view of it, so a
   * coalesced or repeated call still reports the latest state. Returns null past the size limit.
   * Syntax only: it never claims JSON Schema conformance.
   */
  project: (rawText: string) => StreamStructuredOutputProjection | null;
};

const toClosedValues = (result: StructuredOutputParseResult): StreamStructuredOutputClosedValue[] => {
  if (
    result.status !== STRUCTURED_OUTPUT_PARSE_STATUS.PARTIAL &&
    result.status !== STRUCTURED_OUTPUT_PARSE_STATUS.COMPLETE
  ) {
    return [];
  }
  return result.closed.flatMap((entry) => {
    const value = toJsonValue(entry.value);
    return value === undefined ? [] : [{ path: [...entry.path], value }];
  });
};

const toProjection = (
  result: StructuredOutputParseResult,
  closed: readonly StreamStructuredOutputClosedValue[],
): StreamStructuredOutputProjection => {
  switch (result.status) {
    case STRUCTURED_OUTPUT_PARSE_STATUS.PARTIAL:
      return { status: "partial", snapshot: toJsonValue(result.snapshot) ?? null, value: null, closed: [...closed] };
    case STRUCTURED_OUTPUT_PARSE_STATUS.COMPLETE:
      return { status: "complete", snapshot: null, value: toJsonValue(result.value) ?? null, closed: [...closed] };
    case STRUCTURED_OUTPUT_PARSE_STATUS.INVALID:
      return { status: "invalid", snapshot: null, value: null, closed: [...closed] };
    default:
      return { status: "empty", snapshot: null, value: null, closed: [] };
  }
};

/**
 * Stateful projector for one generation. Only the appended suffix is parsed; text that does
 * not extend the previously consumed text restarts the parser. Read-only view of the raw text.
 */
export const createStreamStructuredOutputProjector = (): StreamStructuredOutputProjector => {
  let parser: StructuredOutputParser = createStructuredOutputParser();
  let consumed = "";
  let closed: StreamStructuredOutputClosedValue[] = [];
  let last: StreamStructuredOutputProjection = toProjection({ status: STRUCTURED_OUTPUT_PARSE_STATUS.EMPTY }, closed);
  return {
    project: (rawText) => {
      if (rawText.length > STREAM_PROJECTION_MAX_CHARS) return null;
      if (rawText === consumed) return last;
      if (!rawText.startsWith(consumed)) {
        parser = createStructuredOutputParser();
        consumed = "";
        closed = [];
      }
      const result = parser.push(rawText.slice(consumed.length));
      consumed = rawText;
      closed = [...closed, ...toClosedValues(result)];
      last = toProjection(result, closed);
      return last;
    },
  };
};
