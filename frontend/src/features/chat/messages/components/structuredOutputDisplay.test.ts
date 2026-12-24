import { describe, expect, it } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { FINISH_REASON } from "@/types/api/contracts.gen";
import type { ChatParams, FinishReason } from "@/types/api/types.gen";
import {
  createStructuredOutputStreamProjector,
  isStructuredOutputStreaming,
  resolveStructuredOutputDisplay,
  STRUCTURED_OUTPUT_DISPLAY_KIND,
  STRUCTURED_OUTPUT_FORMAT_MAX_CHARS,
  toJsonCodeFence,
} from "./structuredOutputDisplay";

const JSON_OBJECT: ChatParams["response_format"] = { type: "json_object" };
const JSON_SCHEMA: ChatParams["response_format"] = {
  type: "json_schema",
  json_schema: { name: "answer", schema: { type: "object" } },
};

const build = ({
  responseFormat,
  finishReason = FINISH_REASON.STOP,
  role = "assistant",
  isStreaming = false,
}: {
  responseFormat?: ChatParams["response_format"];
  finishReason?: FinishReason;
  role?: "assistant" | "user";
  isStreaming?: boolean;
}) =>
  createTestMessage({
    id: "m1",
    role,
    isStreaming,
    generation_request: responseFormat === undefined ? undefined : { chat_params: { response_format: responseFormat } },
    generation_result: { finish_reason: finishReason },
  });

const formatted = (text: string) => ({ kind: STRUCTURED_OUTPUT_DISPLAY_KIND.FORMATTED, formattedText: text });
const unparseable = { kind: STRUCTURED_OUTPUT_DISPLAY_KIND.UNPARSEABLE };

describe("resolveStructuredOutputDisplay", () => {
  it.each([
    ["json_object", JSON_OBJECT],
    ["json_schema", JSON_SCHEMA],
  ])("formats parseable output for %s", (_name, responseFormat) => {
    expect(resolveStructuredOutputDisplay(build({ responseFormat }), '{"a":1,"b":[true,null]}')).toEqual(
      formatted('{\n  "a": 1,\n  "b": [\n    true,\n    null\n  ]\n}'),
    );
  });

  it("accepts top-level arrays and scalars", () => {
    expect(resolveStructuredOutputDisplay(build({ responseFormat: JSON_OBJECT }), "[1,2]")).toEqual(
      formatted("[\n  1,\n  2\n]"),
    );
    expect(resolveStructuredOutputDisplay(build({ responseFormat: JSON_OBJECT }), "42")).toEqual(formatted("42"));
  });

  it("reports unparseable text without repairing it", () => {
    expect(resolveStructuredOutputDisplay(build({ responseFormat: JSON_OBJECT }), '{"a": 1')).toEqual(unparseable);
    expect(resolveStructuredOutputDisplay(build({ responseFormat: JSON_OBJECT }), 'Sure! {"a":1}')).toEqual(
      unparseable,
    );
  });

  it.each([FINISH_REASON.LENGTH, FINISH_REASON.ABORTED, FINISH_REASON.CONTENT_FILTER])(
    "treats finish_reason %s as incomplete even when the text parses",
    (finishReason) => {
      expect(resolveStructuredOutputDisplay(build({ responseFormat: JSON_OBJECT, finishReason }), '{"a":1}')).toEqual(
        unparseable,
      );
    },
  );

  it("treats a failed generation as incomplete even when the text parses", () => {
    const message = build({ responseFormat: JSON_OBJECT });
    message.generation_result = { failure: { source: "server_observed" } };
    expect(resolveStructuredOutputDisplay(message, '{"a":1}')).toEqual(unparseable);
  });

  it.each([
    ["no generation record", undefined],
    ["text format", { type: "text" }],
    ["null format", null],
  ] satisfies [string, ChatParams["response_format"]][])("does not apply with %s", (_name, responseFormat) => {
    expect(resolveStructuredOutputDisplay(build({ responseFormat }), '{"a":1}')).toBeNull();
  });

  it("does not apply to user messages or streaming messages", () => {
    expect(resolveStructuredOutputDisplay(build({ responseFormat: JSON_OBJECT, role: "user" }), '{"a":1}')).toBeNull();
    expect(
      resolveStructuredOutputDisplay(build({ responseFormat: JSON_OBJECT, isStreaming: true }), '{"a":1}'),
    ).toBeNull();
  });

  it.each(["", "  \n"])("reports empty or whitespace-only finished text %j as unparseable", (text) => {
    expect(resolveStructuredOutputDisplay(build({ responseFormat: JSON_OBJECT }), text)).toEqual(unparseable);
  });

  it("does not apply to text over the size limit", () => {
    const huge = `"${"x".repeat(STRUCTURED_OUTPUT_FORMAT_MAX_CHARS)}"`;
    expect(resolveStructuredOutputDisplay(build({ responseFormat: JSON_OBJECT }), huge)).toBeNull();
  });
});

describe("toJsonCodeFence", () => {
  it("uses a three backtick fence by default", () => {
    expect(toJsonCodeFence("{}")).toBe("```json\n{}\n```");
  });

  it("lengthens the fence beyond any backtick run in the content", () => {
    expect(toJsonCodeFence('"a ```` b"')).toBe('`````json\n"a ```` b"\n`````');
  });
});

describe("createStructuredOutputStreamProjector", () => {
  it("projects provisional structure per growing text and keeps the raw text out of it", () => {
    const projector = createStructuredOutputStreamProjector();
    expect(projector.project("")).toEqual({ kind: "none" });
    expect(projector.project('{"a":"x')).toEqual({ kind: "provisional", formattedText: '{\n  "a": "x"\n}' });
    expect(projector.project('{"a":"xy","b":[1,')).toEqual({
      kind: "provisional",
      formattedText: '{\n  "a": "xy",\n  "b": [\n    1\n  ]\n}',
    });
  });

  it("reports invalid text and restarts when the text is replaced", () => {
    const projector = createStructuredOutputStreamProjector();
    expect(projector.project("Sure!")).toEqual({ kind: "invalid" });
    expect(projector.project("[1]")).toEqual({ kind: "provisional", formattedText: "[\n  1\n]" });
  });

  it("stops projecting beyond the size limit", () => {
    const projector = createStructuredOutputStreamProjector();
    expect(projector.project(`"${"x".repeat(STRUCTURED_OUTPUT_FORMAT_MAX_CHARS)}`)).toEqual({ kind: "none" });
  });
});

describe("isStructuredOutputStreaming", () => {
  it("applies only to streaming assistant messages with a JSON response format", () => {
    expect(isStructuredOutputStreaming(build({ responseFormat: JSON_SCHEMA, isStreaming: true }))).toBe(true);
    expect(isStructuredOutputStreaming(build({ responseFormat: JSON_SCHEMA }))).toBe(false);
    expect(isStructuredOutputStreaming(build({ responseFormat: undefined, isStreaming: true }))).toBe(false);
    expect(isStructuredOutputStreaming(build({ responseFormat: { type: "text" }, isStreaming: true }))).toBe(false);
  });
});
