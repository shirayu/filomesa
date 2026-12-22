import { describe, expect, it } from "vitest";
import { createStructuredOutputParser } from "./incrementalJsonParser";
import { STRUCTURED_OUTPUT_PARSE_STATUS as S } from "./incrementalJsonTypes";

const feed = (chunks: readonly string[]) => {
  const parser = createStructuredOutputParser();
  return chunks.map((chunk) => parser.push(chunk));
};

const COMPLETE_DOCUMENTS = [
  '{"a":1,"b":[true,null,"x\\n\\u00e9\\"y"],"c":{"d":-1.5e+2,"e":{}},"f":[]}',
  ' \n[1, 2.5, {"k": "v"}, [[]], 0]\n',
  '"plain \\\\ string"',
  "true",
  "null",
  '{"__proto__":{"x":1},"emoji":"😀"}',
];

describe("incremental JSON parser: partial states by chunk", () => {
  it("publishes provisional snapshots without confirming open values", () => {
    const results = feed(['{"name":"Al', 'ice","tags":["a', '","b"', '],"n":1', "2", "}"]);
    expect(results.map((r) => r.status)).toEqual([S.PARTIAL, S.PARTIAL, S.PARTIAL, S.PARTIAL, S.PARTIAL, S.COMPLETE]);
    expect(results[0]).toMatchObject({ snapshot: { name: "Al" }, closed: [] });
    expect(results[1]).toMatchObject({
      snapshot: { name: "Alice", tags: ["a"] },
      closed: [{ path: ["name"], value: "Alice" }],
    });
    expect(results[2]).toMatchObject({
      snapshot: { name: "Alice", tags: ["a", "b"] },
      closed: [
        { path: ["tags", 0], value: "a" },
        { path: ["tags", 1], value: "b" },
      ],
    });
    // The number 1 / 12 is not confirmed until a delimiter arrives.
    expect(results[3]).toMatchObject({
      closed: [{ path: ["tags"], value: ["a", "b"] }],
      snapshot: { tags: ["a", "b"] },
    });
    expect(results[4]).toMatchObject({ snapshot: { name: "Alice", tags: ["a", "b"] } });
    expect(results[4]).not.toMatchObject({ snapshot: { n: expect.anything() } });
    expect(results[5]).toMatchObject({
      value: { name: "Alice", tags: ["a", "b"], n: 12 },
      closed: [
        { path: ["n"], value: 12 },
        { path: [], value: { name: "Alice", tags: ["a", "b"], n: 12 } },
      ],
    });
  });

  it("keeps incomplete escapes and keys out of the snapshot", () => {
    const [afterEscape, afterKey, afterColon] = feed(['{"a":"x\\u00', 'e9","b', '":']);
    expect(afterEscape).toMatchObject({ snapshot: { a: "x" } });
    expect(afterKey).toMatchObject({ snapshot: { a: "x\u00e9" } });
    expect(afterColon).toMatchObject({ snapshot: { a: "x\u00e9" } });
  });

  it("reports empty until non-whitespace input", () => {
    expect(feed(["", "  \n"]).map((r) => r.status)).toEqual([S.EMPTY, S.EMPTY]);
  });

  it("does not confirm partial literals", () => {
    const [result] = feed(['{"a":nul']);
    expect(result).toMatchObject({ status: S.PARTIAL, snapshot: {}, closed: [] });
  });
});

describe("incremental JSON parser: terminal states", () => {
  it.each([
    ["trailing text", '{"a":1} x', 8],
    ["leading prose", "Sure", 0],
    ["trailing comma", "[1,]", 3],
    ["unquoted key", "{a:1}", 1],
    ["bad escape", '"\\x"', 2],
    ["bad unicode escape", '"\\u12G4"', 5],
    ["raw control char in string", '"a\nb"', 2],
    ["leading zero", "[01]", 2],
    ["bad literal", "[nul1]", 4],
    ["missing colon", '{"a" 1}', 5],
  ])("marks %s invalid", (_name, text) => {
    expect(feed([text]).at(-1)?.status).toBe(S.INVALID);
    expect(() => JSON.parse(text)).toThrow();
  });

  it("reports the invalid offset and stays invalid", () => {
    const parser = createStructuredOutputParser();
    expect(parser.push('{"a":1} x')).toEqual({ status: S.INVALID, offset: 8 });
    expect(parser.push("{}")).toEqual({ status: S.INVALID, offset: 8 });
    expect(parser.finish()).toEqual({ status: S.INVALID, offset: 8 });
  });

  it("finish reports incomplete input with its provisional snapshot", () => {
    const parser = createStructuredOutputParser();
    parser.push('{"a":[1,');
    expect(parser.finish()).toEqual({ status: S.INCOMPLETE, snapshot: { a: [1] } });
  });

  it("finish reports an empty stream as empty", () => {
    expect(createStructuredOutputParser().finish()).toEqual({ status: S.EMPTY });
  });

  it("confirms a top-level number only at EOF", () => {
    const parser = createStructuredOutputParser();
    expect(parser.push("12").status).toBe(S.PARTIAL);
    expect(parser.finish()).toMatchObject({ status: S.COMPLETE, value: 12 });
  });

  it("rejects a malformed top-level number at EOF", () => {
    const parser = createStructuredOutputParser();
    parser.push("1.");
    expect(parser.finish().status).toBe(S.INVALID);
  });
});

describe("incremental JSON parser: arbitrary chunk boundaries", () => {
  it.each(COMPLETE_DOCUMENTS)("matches JSON.parse for every two-way split of %s", (text) => {
    const expected: unknown = JSON.parse(text);
    for (let cut = 0; cut <= text.length; cut += 1) {
      const parser = createStructuredOutputParser();
      parser.push(text.slice(0, cut));
      parser.push(text.slice(cut));
      expect(parser.finish()).toMatchObject({ status: S.COMPLETE, value: expected });
    }
  });

  it.each(COMPLETE_DOCUMENTS)("matches JSON.parse when fed one character at a time: %s", (text) => {
    const parser = createStructuredOutputParser();
    for (const ch of text) parser.push(ch);
    const result = parser.finish();
    expect(result).toMatchObject({ status: S.COMPLETE, value: JSON.parse(text) });
  });

  it("delivers each closed value exactly once across chunks", () => {
    const parser = createStructuredOutputParser();
    const text = '{"a":[1,2],"b":"x"}';
    const paths: string[] = [];
    for (const ch of text) {
      const result = parser.push(ch);
      if ("closed" in result) paths.push(...result.closed.map((c) => JSON.stringify(c.path)));
    }
    expect(paths).toEqual(['["a",0]', '["a",1]', '["a"]', '["b"]', "[]"]);
  });
});
