import { describe, expect, it } from "vitest";
import { getSelectableUserReasoningEfforts, isReasoningEffortSupported } from "./reasoningEffortCapabilities";

describe("reasoning effort capability projection", () => {
  it("keeps the existing fixed user vocabulary when the list is unknown", () => {
    expect(getSelectableUserReasoningEfforts(undefined)).toEqual(["none", "low", "medium", "high", "max"]);
    expect(getSelectableUserReasoningEfforts(null)).toEqual(["none", "low", "medium", "high", "max"]);
  });

  it("intersects provider values with user vocabulary", () => {
    expect(getSelectableUserReasoningEfforts(["minimal", "low", "xhigh"])).toEqual(["low"]);
  });

  it("does not offer values for an explicitly empty capability list", () => {
    expect(getSelectableUserReasoningEfforts([])).toEqual([]);
  });

  it("keeps unknown capability data permissive and checks declared values exactly", () => {
    expect(isReasoningEffortSupported("high", null)).toBe(true);
    expect(isReasoningEffortSupported("high", ["high"])).toBe(true);
    expect(isReasoningEffortSupported("high", ["low"])).toBe(false);
  });
});
