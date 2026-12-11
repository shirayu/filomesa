import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import type { DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import { serializeDecisionState, summarizeDecisionInput, summarizeDecisionOutput } from "./decisionSummary";

interface SummaryExample {
  name: string;
  input: DecisionInputPart;
  input_summary: string;
  output: DecisionOutputPart;
  output_summary: string;
}

// Literal examples are authored independently of the implementation.
const examples: SummaryExample[] = JSON.parse(
  fs.readFileSync(path.resolve(process.cwd(), "tests/fixtures/decision_summary/examples.json"), "utf8"),
);

describe("decision summaries", () => {
  it.each(examples)("matches the shared literal example: $name", (example) => {
    expect(summarizeDecisionInput(example.input)).toBe(example.input_summary);
    expect(summarizeDecisionOutput(example.output)).toBe(example.output_summary);
  });
});

describe("serializeDecisionState", () => {
  it("passes text through and renders JSON with sorted keys and no whitespace", () => {
    expect(serializeDecisionState("plain text")).toBe("plain text");
    expect(serializeDecisionState({ b: 2, a: [1, true, null], c: { z: "x", y: 0.5 } })).toBe(
      '{"a":[1,true,null],"b":2,"c":{"y":0.5,"z":"x"}}',
    );
    expect(serializeDecisionState(null)).toBe("null");
  });
});
