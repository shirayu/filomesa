import { describe, expect, it } from "vitest";
import { createTestUserSetting } from "./useChatPageEffects.testUtils";

describe("createTestUserSetting", () => {
  it("returns a generated-contract-valid setting fixture", () => {
    const setting = createTestUserSetting({
      settings: { display: { timezone: "UTC" }, chat: { title_generation: { auto_title_generation_enabled: true } } },
    });

    expect(setting.settings).toMatchObject({
      display: { timezone: "UTC" },
      chat: { title_generation: { auto_title_generation_enabled: true } },
    });
  });

  it("rejects non-object and contract-invalid overrides", () => {
    expect(() => createTestUserSetting(null)).toThrow("Test setting overrides must be an object");
    expect(() => createTestUserSetting({ settings: { display: { timezone: "invalid" } } })).toThrow();
  });
});
