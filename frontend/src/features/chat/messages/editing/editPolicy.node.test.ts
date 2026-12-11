import { describe, expect, it } from "vitest";
import { MESSAGE_ROLE, MESSAGE_ROLE_VALUES } from "@/types/api/contracts.gen";
import { getEditSubmitPolicy, isPersistedMessageRole } from "./editPolicy";

describe("message edit role policy", () => {
  it("uses the generated persisted role contract", () => {
    expect(MESSAGE_ROLE_VALUES).toEqual([MESSAGE_ROLE.USER, MESSAGE_ROLE.ASSISTANT, MESSAGE_ROLE.SYSTEM]);
    expect(isPersistedMessageRole("tool")).toBe(false);
  });

  it.each([
    ["user", false, true, "generate"],
    ["assistant", false, true, "continue"],
    ["assistant", true, false, "none"],
    ["system", false, false, "none"],
  ] as const)("applies submit policy for %s", (role, hasImageChanges, allowed, behavior) => {
    expect(getEditSubmitPolicy(role, hasImageChanges)).toEqual({ allowed, behavior });
  });
});
