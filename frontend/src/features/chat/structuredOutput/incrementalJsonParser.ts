/**
 * Incremental JSON parser for Structured Outputs projection.
 *
 * Each stream delta is fed exactly once. The parser separates three concepts:
 * - provisional snapshot: a display-only value with open containers closed and open strings kept
 *   as-is; it is never persisted and never a confirmed value;
 * - closed values: syntactically closed values, delivered once each, with their path;
 * - document completion: the root value is closed and only whitespace follows.
 * Syntax completion says nothing about JSON Schema conformance or application semantics.
 *
 * Numbers are only closed by a following delimiter (or EOF for a top-level number), so a number
 * such as `1.` or `12` is never published as confirmed while it may still grow.
 * It depends on neither React nor the workflow runtime.
 */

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

type ObjectFrame = {
  type: "object";
  value: Record<string, unknown>;
  pendingKey: string | null;
  expect: "keyOrEnd" | "key" | "colon" | "value" | "commaOrEnd";
};
type ArrayFrame = { type: "array"; value: unknown[]; expect: "valueOrEnd" | "value" | "commaOrEnd" };
type Frame = ObjectFrame | ArrayFrame;

type Token =
  | { type: "string"; isKey: boolean; text: string; escape: string | null }
  | { type: "number"; text: string }
  | { type: "literal"; text: string };

const LITERALS: Readonly<Record<string, { text: string; value: unknown }>> = {
  t: { text: "true", value: true },
  f: { text: "false", value: false },
  n: { text: "null", value: null },
};
const SIMPLE_ESCAPES: Readonly<Record<string, string>> = {
  '"': '"',
  "\\": "\\",
  "/": "/",
  b: "\b",
  f: "\f",
  n: "\n",
  r: "\r",
  t: "\t",
};
const NUMBER_PATTERN = /^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?$/;
const NUMBER_CHAR_PATTERN = /[0-9eE+\-.]/;
const HEX4_PATTERN = /^[0-9a-fA-F]{4}$/;
const WHITESPACE = new Set([" ", "\t", "\n", "\r"]);

const setOwn = (target: Record<string, unknown>, key: string, value: unknown) => {
  // defineProperty keeps a `__proto__` key as data, like JSON.parse.
  Object.defineProperty(target, key, { value, enumerable: true, writable: true, configurable: true });
};

export const createStructuredOutputParser = (): StructuredOutputParser => {
  const stack: Frame[] = [];
  let token: Token | null = null;
  let rootValue: unknown;
  let done = false;
  let started = false;
  let invalidOffset: number | null = null;
  let offset = 0;
  let closed: ClosedJsonValue[] = [];

  const invalidate = () => {
    invalidOffset ??= offset;
  };

  const currentPath = (): JsonPathSegment[] =>
    stack.map((frame) => (frame.type === "object" ? (frame.pendingKey ?? "") : frame.value.length));

  const attach = (value: unknown) => {
    closed.push({ path: currentPath(), value });
    const top = stack.at(-1);
    if (top === undefined) {
      rootValue = value;
      done = true;
    } else if (top.type === "object") {
      if (top.pendingKey !== null) setOwn(top.value, top.pendingKey, value);
      top.pendingKey = null;
      top.expect = "commaOrEnd";
    } else {
      top.value.push(value);
      top.expect = "commaOrEnd";
    }
  };

  const closeNumber = (): boolean => {
    if (token?.type !== "number") return true;
    const text = token.text;
    token = null;
    if (!NUMBER_PATTERN.test(text)) {
      invalidate();
      return false;
    }
    attach(Number(text));
    return true;
  };

  const consumeToken = (ch: string): boolean => {
    if (token === null) return false;
    if (token.type === "number") {
      if (NUMBER_CHAR_PATTERN.test(ch)) {
        token.text += ch;
        return true;
      }
      closeNumber();
      return invalidOffset !== null;
    }
    if (token.type === "literal") {
      token.text += ch;
      const target = LITERALS[token.text[0] ?? ""];
      if (target === undefined || !target.text.startsWith(token.text)) {
        invalidate();
      } else if (target.text === token.text) {
        token = null;
        attach(target.value);
      }
      return true;
    }
    // string
    if (token.escape !== null) {
      if (token.escape === "") {
        if (ch === "u") token.escape = "u";
        else if (ch in SIMPLE_ESCAPES) {
          token.text += SIMPLE_ESCAPES[ch];
          token.escape = null;
        } else invalidate();
      } else {
        token.escape += ch;
        if (token.escape.length === 5) {
          const hex = token.escape.slice(1);
          if (HEX4_PATTERN.test(hex)) {
            token.text += String.fromCharCode(Number.parseInt(hex, 16));
            token.escape = null;
          } else invalidate();
        }
      }
      return true;
    }
    if (ch === "\\") {
      token.escape = "";
    } else if (ch === '"') {
      const finished = token;
      token = null;
      if (finished.isKey) {
        const top = stack.at(-1);
        if (top?.type === "object") {
          top.pendingKey = finished.text;
          top.expect = "colon";
        }
      } else {
        attach(finished.text);
      }
    } else if (ch.charCodeAt(0) < 0x20) {
      invalidate();
    } else {
      token.text += ch;
    }
    return true;
  };

  const beginValue = (ch: string) => {
    if (ch === "{") stack.push({ type: "object", value: {}, pendingKey: null, expect: "keyOrEnd" });
    else if (ch === "[") stack.push({ type: "array", value: [], expect: "valueOrEnd" });
    else if (ch === '"') token = { type: "string", isKey: false, text: "", escape: null };
    else if (ch === "-" || (ch >= "0" && ch <= "9")) token = { type: "number", text: ch };
    else if (ch in LITERALS) token = { type: "literal", text: ch };
    else invalidate();
  };

  const closeContainer = () => {
    const frame = stack.pop();
    if (frame !== undefined) attach(frame.value);
  };

  const consumeStructural = (ch: string) => {
    if (WHITESPACE.has(ch)) return;
    if (done) {
      invalidate();
      return;
    }
    started = true;
    const top = stack.at(-1);
    if (top === undefined) {
      beginValue(ch);
    } else if (top.type === "object") {
      switch (top.expect) {
        case "keyOrEnd":
          if (ch === "}") closeContainer();
          else if (ch === '"') token = { type: "string", isKey: true, text: "", escape: null };
          else invalidate();
          break;
        case "key":
          if (ch === '"') token = { type: "string", isKey: true, text: "", escape: null };
          else invalidate();
          break;
        case "colon":
          if (ch === ":") top.expect = "value";
          else invalidate();
          break;
        case "value":
          beginValue(ch);
          break;
        case "commaOrEnd":
          if (ch === ",") top.expect = "key";
          else if (ch === "}") closeContainer();
          else invalidate();
          break;
      }
    } else {
      switch (top.expect) {
        case "valueOrEnd":
          if (ch === "]") closeContainer();
          else beginValue(ch);
          break;
        case "value":
          beginValue(ch);
          break;
        case "commaOrEnd":
          if (ch === ",") top.expect = "value";
          else if (ch === "]") closeContainer();
          else invalidate();
          break;
      }
    }
  };

  const snapshot = (): unknown => {
    let child: unknown;
    let hasChild = false;
    if (token?.type === "string" && !token.isKey) {
      child = token.text;
      hasChild = true;
    }
    for (let i = stack.length - 1; i >= 0; i -= 1) {
      const frame = stack[i];
      if (frame === undefined) continue;
      if (frame.type === "object") {
        const copy: Record<string, unknown> = {};
        for (const [key, value] of Object.entries(frame.value)) setOwn(copy, key, value);
        if (hasChild && frame.pendingKey !== null) setOwn(copy, frame.pendingKey, child);
        child = copy;
      } else {
        const copy = [...frame.value];
        if (hasChild) copy.push(child);
        child = copy;
      }
      hasChild = true;
    }
    return hasChild ? child : undefined;
  };

  const result = (): StructuredOutputParseResult => {
    const delta = closed;
    closed = [];
    if (invalidOffset !== null) return { status: STRUCTURED_OUTPUT_PARSE_STATUS.INVALID, offset: invalidOffset };
    if (done) return { status: STRUCTURED_OUTPUT_PARSE_STATUS.COMPLETE, value: rootValue, closed: delta };
    if (!started) return { status: STRUCTURED_OUTPUT_PARSE_STATUS.EMPTY };
    return { status: STRUCTURED_OUTPUT_PARSE_STATUS.PARTIAL, snapshot: snapshot(), closed: delta };
  };

  return {
    push: (delta) => {
      for (const ch of delta) {
        if (invalidOffset !== null) break;
        started ||= !WHITESPACE.has(ch);
        // A number ended by this character is closed but the character is still structure.
        if (!consumeToken(ch)) consumeStructural(ch);
        offset += ch.length;
      }
      return result();
    },
    finish: () => {
      if (invalidOffset === null && stack.length === 0 && token?.type === "number") closeNumber();
      const base = result();
      if (base.status === STRUCTURED_OUTPUT_PARSE_STATUS.PARTIAL) {
        return { status: STRUCTURED_OUTPUT_PARSE_STATUS.INCOMPLETE, snapshot: base.snapshot };
      }
      return base;
    },
  };
};
