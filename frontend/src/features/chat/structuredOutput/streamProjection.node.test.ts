import { describe, expect, it } from "vitest";
import { createStreamStructuredOutputProjector, STREAM_PROJECTION_MAX_CHARS } from "./streamProjection";

describe("createStreamStructuredOutputProjector", () => {
  it("reports empty before any non-whitespace text", () => {
    const projector = createStreamStructuredOutputProjector();
    expect(projector.project("")).toEqual({ status: "empty", snapshot: null, value: null, closed: [] });
    expect(projector.project("  ")?.status).toBe("empty");
  });

  it("separates a provisional snapshot from syntactically closed values", () => {
    const projector = createStreamStructuredOutputProjector();
    const projection = projector.project('{"a":1,"b":"par');

    expect(projection?.status).toBe("partial");
    expect(projection?.value).toBeNull();
    expect(projection?.snapshot).toEqual({ a: 1, b: "par" });
    expect(projection?.closed).toEqual([{ path: ["a"], value: 1 }]);
  });

  it("reports the final value once the document closes", () => {
    const projector = createStreamStructuredOutputProjector();
    projector.project('{"a":1,');
    const projection = projector.project('{"a":1,"b":[true]}');

    expect(projection?.status).toBe("complete");
    expect(projection?.value).toEqual({ a: 1, b: [true] });
    expect(projection?.snapshot).toBeNull();
    expect(projection?.closed).toEqual(
      expect.arrayContaining([
        { path: ["a"], value: 1 },
        { path: ["b"], value: [true] },
      ]),
    );
  });

  it("gives the same cumulative view whether chunks arrive one by one or coalesced", () => {
    const text = '{"a":1,"b":{"c":[2,3]},"d":"x"}';
    const stepwise = createStreamStructuredOutputProjector();
    let last = stepwise.project("");
    for (let end = 1; end <= text.length; end++) {
      last = stepwise.project(text.slice(0, end));
    }
    const coalesced = createStreamStructuredOutputProjector().project(text);

    expect(last?.status).toBe("complete");
    expect(coalesced?.status).toBe("complete");
    expect(coalesced?.value).toEqual({ a: 1, b: { c: [2, 3] }, d: "x" });
    expect(last?.value).toEqual(coalesced?.value);
    expect(new Set(last?.closed.map((c) => JSON.stringify(c)))).toEqual(
      new Set(coalesced?.closed.map((c) => JSON.stringify(c))),
    );
  });

  it("returns the same projection for a repeated identical text", () => {
    const projector = createStreamStructuredOutputProjector();
    const first = projector.project('{"a":1,"b"');
    expect(projector.project('{"a":1,"b"')).toEqual(first);
    expect(first?.closed).toEqual([{ path: ["a"], value: 1 }]);
  });

  it("restarts when the text does not extend the previous text", () => {
    const projector = createStreamStructuredOutputProjector();
    projector.project('{"a":1,');
    const projection = projector.project('{"z":9,');

    expect(projection?.snapshot).toEqual({ z: 9 });
    expect(projection?.closed).toEqual([{ path: ["z"], value: 9 }]);
  });

  it("reports invalid syntax and keeps it invalid", () => {
    const projector = createStreamStructuredOutputProjector();
    expect(projector.project("not json")?.status).toBe("invalid");
    expect(projector.project("not json!")?.status).toBe("invalid");
  });

  it("returns null beyond the size limit", () => {
    expect(createStreamStructuredOutputProjector().project("x".repeat(STREAM_PROJECTION_MAX_CHARS + 1))).toBeNull();
  });
});
