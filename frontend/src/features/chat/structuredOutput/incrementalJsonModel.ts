/** Internal parse-state model shared by the incremental JSON parser; not a public contract. */

export type ObjectFrame = {
  type: "object";
  value: Record<string, unknown>;
  pendingKey: string | null;
  expect: "keyOrEnd" | "key" | "colon" | "value" | "commaOrEnd";
};
export type ArrayFrame = { type: "array"; value: unknown[]; expect: "valueOrEnd" | "value" | "commaOrEnd" };
export type Frame = ObjectFrame | ArrayFrame;

export type Token =
  | { type: "string"; isKey: boolean; text: string; escape: string | null }
  | { type: "number"; text: string }
  | { type: "literal"; text: string };

export const LITERALS: Readonly<Record<string, { text: string; value: unknown }>> = {
  t: { text: "true", value: true },
  f: { text: "false", value: false },
  n: { text: "null", value: null },
};
export const SIMPLE_ESCAPES: Readonly<Record<string, string>> = {
  '"': '"',
  "\\": "\\",
  "/": "/",
  b: "\b",
  f: "\f",
  n: "\n",
  r: "\r",
  t: "\t",
};
export const NUMBER_PATTERN = /^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?$/;
export const NUMBER_CHAR_PATTERN = /[0-9eE+\-.]/;
export const HEX4_PATTERN = /^[0-9a-fA-F]{4}$/;
export const WHITESPACE = new Set([" ", "\t", "\n", "\r"]);

export const setOwn = (target: Record<string, unknown>, key: string, value: unknown) => {
  // defineProperty keeps a `__proto__` key as data, like JSON.parse.
  Object.defineProperty(target, key, { value, enumerable: true, writable: true, configurable: true });
};

export const newStringToken = (isKey: boolean): Token => ({ type: "string", isKey, text: "", escape: null });

export const copyObject = (frame: ObjectFrame, hasChild: boolean, child: unknown): Record<string, unknown> => {
  const copy: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(frame.value)) setOwn(copy, key, value);
  if (hasChild && frame.pendingKey !== null) setOwn(copy, frame.pendingKey, child);
  return copy;
};

export const copyArray = (frame: ArrayFrame, hasChild: boolean, child: unknown): unknown[] => {
  const copy = [...frame.value];
  if (hasChild) copy.push(child);
  return copy;
};
