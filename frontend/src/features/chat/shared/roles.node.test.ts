import { describe, expect, it } from "vitest";
import { CHAT_ROLE_OPTIONS, CHAT_ROLE_ORDER } from "./roles";

describe("chat role contract", () => {
  it("maps composer modes to domain message roles without tool", () => {
    expect(CHAT_ROLE_ORDER).toEqual(["user", "user_no_generation", "assistant", "system"]);
    expect(Object.values(CHAT_ROLE_OPTIONS).map(({ role }) => role)).toEqual(["user", "user", "assistant", "system"]);
    expect(CHAT_ROLE_OPTIONS.user_no_generation).toMatchObject({
      role: "user",
      shouldGenerateResponse: false,
    });
    expect(Object.keys(CHAT_ROLE_OPTIONS)).not.toContain("tool");
  });
});
