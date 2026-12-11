import { describe, expect, it } from "vitest";
import { getPasswordRequirementState } from "@/utils/passwordRequirements";

describe("getPasswordRequirementState", () => {
  it.each([
    ["length", "Aa1!aaa", "Aa1!aaaa"],
    ["uppercase", "a1!aaaaa", "A1!aaaaa"],
    ["lowercase", "A1!AAAAA", "A1!aAAAA"],
    ["digit", "Aa!aaaaa", "Aa1!aaaa"],
    ["special", "Aa1aaaaa", "Aa1!aaaa"],
    ["printable", "Aa1!aaa\n", "Aa1!aaaa"],
  ] as const)("%s requirement is false for an invalid password and true for a valid one", (key, invalid, valid) => {
    expect(getPasswordRequirementState(invalid)[key]).toBe(false);
    expect(getPasswordRequirementState(valid)[key]).toBe(true);
  });

  it("matches the backend password pattern for a fully valid password", () => {
    const state = getPasswordRequirementState("Aa1!aaaa");
    expect(Object.values(state).every(Boolean)).toBe(true);
  });
});
