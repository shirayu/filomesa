import { describe, expect, it } from "vitest";
import { parseWorkflowId } from "@/types/semantic-types.gen";
import {
  fromWorkflowMini62Id,
  fromWorkflowMini62IdCsvSafe,
  isWorkflowMini62Id,
  toWorkflowMini62Id,
  toWorkflowMini62IdCsv,
} from "@/utils/workflowMini62Id";

describe("workflowMini62Id", () => {
  const uuidA = "00000000-0000-4000-8000-000000000001";
  const uuidB = "00000000-0000-4000-8000-00000000000d";

  it("encodes and decodes workflow id", () => {
    const encoded = toWorkflowMini62Id(parseWorkflowId(uuidA));
    expect(encoded).toBe("wf_1VgEh72lXvTXkH");
    expect(fromWorkflowMini62Id(encoded)).toBe(uuidA);
  });

  it("encodes CSV and decodes safely", () => {
    const encodedCsv = toWorkflowMini62IdCsv(`${uuidA},${uuidB}`);
    expect(encodedCsv).toBe("wf_1VgEh72lXvTXkH,wf_1VgEh72lXvTXkT");
    expect(fromWorkflowMini62IdCsvSafe(encodedCsv)).toBe(`${uuidA},${uuidB}`);
    expect(fromWorkflowMini62IdCsvSafe("wf_invalid,wf_1VgEh72lXvTXkT")).toBe(`wf_invalid,${uuidB}`);
  });

  it("identifies workflow Mini62ID", () => {
    expect(isWorkflowMini62Id("wf_1VgEh72lXvTXkH")).toBe(true);
    expect(isWorkflowMini62Id("chat_1VgEh72lXvTXkH")).toBe(false);
  });
});
