import { describe, expect, it } from "vitest";
import { getSelectableReasoningEfforts, isReasoningEffortSupported } from "./reasoningEffortCapabilities";

describe("reasoning effort capability projection", () => {
  it("keeps the existing fixed default levels when the list is unknown", () => {
    expect(getSelectableReasoningEfforts(undefined)).toEqual(["none", "low", "medium", "high", "max"]);
    expect(getSelectableReasoningEfforts(null)).toEqual(["none", "low", "medium", "high", "max"]);
  });

  it("intersects provider values with user vocabulary", () => {
    expect(getSelectableReasoningEfforts(["minimal", "low", "xhigh"])).toEqual(["minimal", "low", "xhigh"]);
  });

  it("does not offer values for an explicitly empty capability list", () => {
    expect(getSelectableReasoningEfforts([])).toEqual([]);
  });

  it("keeps unknown capability data permissive and checks declared values exactly", () => {
    expect(isReasoningEffortSupported("high", null)).toBe(true);
    expect(isReasoningEffortSupported("high", ["high"])).toBe(true);
    expect(isReasoningEffortSupported("high", ["low"])).toBe(false);
  });
});
