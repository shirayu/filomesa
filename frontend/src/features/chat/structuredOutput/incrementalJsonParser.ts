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

import {
  type ArrayFrame,
  copyArray,
  copyObject,
  type Frame,
  isHex4,
  isJsonNumber,
  isNumberChar,
  LITERALS,
  newStringToken,
  type ObjectFrame,
  SIMPLE_ESCAPES,
  setOwn,
  type Token,
  WHITESPACE,
} from "./incrementalJsonModel";
import {
  type ClosedJsonValue,
  type JsonPathSegment,
  STRUCTURED_OUTPUT_PARSE_STATUS,
  type StructuredOutputParseResult,
  type StructuredOutputParser,
} from "./incrementalJsonTypes";

class IncrementalJsonParser implements StructuredOutputParser {
  private readonly stack: Frame[] = [];
  private token: Token | null = null;
  private rootValue: unknown;
  private done = false;
  private started = false;
  private invalidOffset: number | null = null;
  private offset = 0;
  private closed: ClosedJsonValue[] = [];

  push(delta: string): StructuredOutputParseResult {
    for (const ch of delta) {
      if (this.invalidOffset !== null) break;
      this.started ||= !WHITESPACE.has(ch);
      // A number ended by this character is closed but the character is still structure.
      if (!this.consumeToken(ch)) this.consumeStructural(ch);
      this.offset += ch.length;
    }
    return this.result();
  }

  finish(): StructuredOutputParseResult {
    if (this.invalidOffset === null && this.stack.length === 0 && this.token?.type === "number") this.closeNumber();
    const base = this.result();
    if (base.status === STRUCTURED_OUTPUT_PARSE_STATUS.PARTIAL) {
      return { status: STRUCTURED_OUTPUT_PARSE_STATUS.INCOMPLETE, snapshot: base.snapshot };
    }
    return base;
  }

  private invalidate() {
    this.invalidOffset ??= this.offset;
  }

  private currentPath(): JsonPathSegment[] {
    return this.stack.map((frame) => (frame.type === "object" ? (frame.pendingKey ?? "") : frame.value.length));
  }

  private attach(value: unknown) {
    this.closed.push({ path: this.currentPath(), value });
    const top = this.stack.at(-1);
    if (top === undefined) {
      this.rootValue = value;
      this.done = true;
    } else if (top.type === "object") {
      if (top.pendingKey !== null) setOwn(top.value, top.pendingKey, value);
      top.pendingKey = null;
      top.expect = "commaOrEnd";
    } else {
      top.value.push(value);
      top.expect = "commaOrEnd";
    }
  }

  private closeNumber() {
    if (this.token?.type !== "number") return;
    const text = this.token.text;
    this.token = null;
    if (isJsonNumber(text)) this.attach(Number(text));
    else this.invalidate();
  }

  /** Returns true when the character belonged to the open token. */
  private consumeToken(ch: string): boolean {
    const token = this.token;
    if (token === null) return false;
    if (token.type === "number") {
      if (isNumberChar(ch)) {
        token.text += ch;
        return true;
      }
      this.closeNumber();
      return this.invalidOffset !== null;
    }
    if (token.type === "literal") this.consumeLiteral(token, ch);
    else if (token.escape === null) this.consumeStringChar(token, ch);
    else this.consumeEscape(token, ch);
    return true;
  }

  private consumeLiteral(token: Extract<Token, { type: "literal" }>, ch: string) {
    token.text += ch;
    const target = LITERALS[token.text[0] ?? ""];
    if (target === undefined || !target.text.startsWith(token.text)) {
      this.invalidate();
    } else if (target.text === token.text) {
      this.token = null;
      this.attach(target.value);
    }
  }

  private consumeEscape(token: Extract<Token, { type: "string" }>, ch: string) {
    if (token.escape === "") {
      if (ch === "u") token.escape = "u";
      else if (ch in SIMPLE_ESCAPES) {
        token.text += SIMPLE_ESCAPES[ch];
        token.escape = null;
      } else this.invalidate();
      return;
    }
    const pending = `${token.escape ?? ""}${ch}`;
    token.escape = pending;
    if (pending.length < 5) return;
    const hex = pending.slice(1);
    if (isHex4(hex)) {
      token.text += String.fromCharCode(Number.parseInt(hex, 16));
      token.escape = null;
    } else this.invalidate();
  }

  private consumeStringChar(token: Extract<Token, { type: "string" }>, ch: string) {
    if (ch === "\\") {
      token.escape = "";
    } else if (ch === '"') {
      this.finishString(token);
    } else if (ch.charCodeAt(0) < 0x20) {
      this.invalidate();
    } else {
      token.text += ch;
    }
  }

  private finishString(token: Extract<Token, { type: "string" }>) {
    this.token = null;
    if (!token.isKey) {
      this.attach(token.text);
      return;
    }
    const top = this.stack.at(-1);
    if (top?.type === "object") {
      top.pendingKey = token.text;
      top.expect = "colon";
    }
  }

  private beginValue(ch: string) {
    if (ch === "{") this.stack.push({ type: "object", value: {}, pendingKey: null, expect: "keyOrEnd" });
    else if (ch === "[") this.stack.push({ type: "array", value: [], expect: "valueOrEnd" });
    else if (ch === '"') this.token = newStringToken(false);
    else if (ch === "-" || (ch >= "0" && ch <= "9")) this.token = { type: "number", text: ch };
    else if (ch in LITERALS) this.token = { type: "literal", text: ch };
    else this.invalidate();
  }

  private closeContainer() {
    const frame = this.stack.pop();
    if (frame !== undefined) this.attach(frame.value);
  }

  private consumeStructural(ch: string) {
    if (WHITESPACE.has(ch)) return;
    if (this.done) {
      this.invalidate();
      return;
    }
    this.started = true;
    const top = this.stack.at(-1);
    if (top === undefined) this.beginValue(ch);
    else if (top.type === "object") this.consumeInObject(top, ch);
    else this.consumeInArray(top, ch);
  }

  private consumeInObject(frame: ObjectFrame, ch: string) {
    switch (frame.expect) {
      case "keyOrEnd":
        if (ch === "}") this.closeContainer();
        else this.expectKey(ch);
        break;
      case "key":
        this.expectKey(ch);
        break;
      case "colon":
        if (ch === ":") frame.expect = "value";
        else this.invalidate();
        break;
      case "value":
        this.beginValue(ch);
        break;
      case "commaOrEnd":
        if (ch === ",") frame.expect = "key";
        else if (ch === "}") this.closeContainer();
        else this.invalidate();
        break;
    }
  }

  private expectKey(ch: string) {
    if (ch === '"') this.token = newStringToken(true);
    else this.invalidate();
  }

  private consumeInArray(frame: ArrayFrame, ch: string) {
    switch (frame.expect) {
      case "valueOrEnd":
        if (ch === "]") this.closeContainer();
        else this.beginValue(ch);
        break;
      case "value":
        this.beginValue(ch);
        break;
      case "commaOrEnd":
        if (ch === ",") frame.expect = "value";
        else if (ch === "]") this.closeContainer();
        else this.invalidate();
        break;
    }
  }

  /** Display-only value: open containers closed, open string kept, other open tokens omitted. */
  private snapshot(): unknown {
    let child: unknown;
    let hasChild = false;
    if (this.token?.type === "string" && !this.token.isKey) {
      child = this.token.text;
      hasChild = true;
    }
    for (const frame of [...this.stack].reverse()) {
      child = frame.type === "object" ? copyObject(frame, hasChild, child) : copyArray(frame, hasChild, child);
      hasChild = true;
    }
    return hasChild ? child : undefined;
  }

  private result(): StructuredOutputParseResult {
    const delta = this.closed;
    this.closed = [];
    if (this.invalidOffset !== null) {
      return { status: STRUCTURED_OUTPUT_PARSE_STATUS.INVALID, offset: this.invalidOffset };
    }
    if (this.done) return { status: STRUCTURED_OUTPUT_PARSE_STATUS.COMPLETE, value: this.rootValue, closed: delta };
    if (!this.started) return { status: STRUCTURED_OUTPUT_PARSE_STATUS.EMPTY };
    return { status: STRUCTURED_OUTPUT_PARSE_STATUS.PARTIAL, snapshot: this.snapshot(), closed: delta };
  }
}

export const createStructuredOutputParser = (): StructuredOutputParser => new IncrementalJsonParser();
