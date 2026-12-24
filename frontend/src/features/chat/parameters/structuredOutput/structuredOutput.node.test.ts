import { describe, expect, it } from "vitest";
import { isStructuredResponseFormat, resolveStructuredOutput, STRUCTURED_OUTPUT_MODE } from "./structuredOutput";

describe("resolveStructuredOutput", () => {
  it("sends no response_format for Default, whatever schema text remains in the draft", () => {
    expect(resolveStructuredOutput({ mode: STRUCTURED_OUTPUT_MODE.DEFAULT, schemaText: "{bad" })).toEqual({
      status: "ok",
      responseFormat: null,
    });
  });

  it("builds json_object without a schema", () => {
    expect(resolveStructuredOutput({ mode: STRUCTURED_OUTPUT_MODE.JSON_OBJECT, schemaText: "" })).toEqual({
      status: "ok",
      responseFormat: { type: "json_object" },
    });
  });

  it("wraps the pasted schema body with the fixed name and no strict flag", () => {
    const result = resolveStructuredOutput({
      mode: STRUCTURED_OUTPUT_MODE.JSON_SCHEMA,
      schemaText: '{"type":"object","properties":{"a":{"type":"string"}}}',
    });
    expect(result).toEqual({
      status: "ok",
      responseFormat: {
        type: "json_schema",
        json_schema: { name: "response", schema: { type: "object", properties: { a: { type: "string" } } } },
      },
    });
  });

  it.each([
    ["  ", "schemaEmpty"],
    ["{not json", "schemaNotJson"],
    ["[1]", "schemaNotObject"],
    ["null", "schemaNotObject"],
    ['"text"', "schemaNotObject"],
  ])("rejects schema text %j as %s", (schemaText, reason) => {
    expect(resolveStructuredOutput({ mode: STRUCTURED_OUTPUT_MODE.JSON_SCHEMA, schemaText })).toEqual({
      status: "invalid",
      reason,
    });
  });

  it.each([
    '{"type":"json_schema"}',
    '{"type":"nonsense"}',
    '{"type":"object","properties":5}',
    '{"type":["object","bogus"]}',
    '{"type":"object","properties":{"nested":{"type":"nonsense"}}}',
    '{"type":"array","items":{"type":"bogus"}}',
    '{"anyOf":[{"type":"bogus"}]}',
  ])("rejects malformed schema %s before sending", (schemaText) => {
    expect(resolveStructuredOutput({ mode: STRUCTURED_OUTPUT_MODE.JSON_SCHEMA, schemaText }).status).toBe("invalid");
  });

  it.each([
    '{"type":"object","properties":{"type":{"type":"string"}}}',
    '{"type":["object","null"],"properties":{"value":{"enum":["bogus"]}}}',
    '{"type":"array","items":{"type":"integer"}}',
    '{"anyOf":[{"type":"string"},{"type":"null"}]}',
    '{"type":"object","properties":{"enabled":true}}',
    '{"anyOf":[true,{"type":"null"}]}',
  ])("accepts schema values outside schema positions: %s", (schemaText) => {
    expect(resolveStructuredOutput({ mode: STRUCTURED_OUTPUT_MODE.JSON_SCHEMA, schemaText }).status).toBe("ok");
  });
});

describe("isStructuredResponseFormat", () => {
  it.each([
    [undefined, false],
    [null, false],
    [{ type: "text" }, false],
    [{ type: "json_object" }, true],
    [{ type: "json_schema" }, true],
  ])("%j -> %s", (value, expected) => {
    expect(isStructuredResponseFormat(value)).toBe(expected);
  });
});
