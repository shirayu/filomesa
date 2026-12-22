/** Result vocabulary of the incremental JSON parser; see `incrementalJsonParser.ts` for semantics. */

export const STRUCTURED_OUTPUT_PARSE_STATUS = {
  /** No non-whitespace input yet. */
  EMPTY: "empty",
  /** Valid so far; the document is not closed. */
  PARTIAL: "partial",
  /** The root value is closed and nothing but whitespace followed. */
  COMPLETE: "complete",
  /** The input is not JSON; the parser stays in this state. */
  INVALID: "invalid",
  /** Only from `finish()`: input ended before the document closed (EOF / Stop). */
  INCOMPLETE: "incomplete",
} as const;

export type StructuredOutputParseStatus =
  (typeof STRUCTURED_OUTPUT_PARSE_STATUS)[keyof typeof STRUCTURED_OUTPUT_PARSE_STATUS];

export type JsonPathSegment = string | number;

export type ClosedJsonValue = { path: readonly JsonPathSegment[]; value: unknown };

export type StructuredOutputParseResult =
  | { status: typeof STRUCTURED_OUTPUT_PARSE_STATUS.EMPTY }
  | {
      status: typeof STRUCTURED_OUTPUT_PARSE_STATUS.PARTIAL;
      snapshot: unknown;
      closed: readonly ClosedJsonValue[];
    }
  | {
      status: typeof STRUCTURED_OUTPUT_PARSE_STATUS.COMPLETE;
      value: unknown;
      closed: readonly ClosedJsonValue[];
    }
  | { status: typeof STRUCTURED_OUTPUT_PARSE_STATUS.INVALID; offset: number }
  | { status: typeof STRUCTURED_OUTPUT_PARSE_STATUS.INCOMPLETE; snapshot: unknown };

export type StructuredOutputParser = {
  /** Feeds the next delta. `closed` covers values closed by this delta only. */
  push: (delta: string) => StructuredOutputParseResult;
  /** Signals EOF / Stop. */
  finish: () => StructuredOutputParseResult;
};
