import { describe, expect, it } from "vitest";
import { createApiKeySchema } from "./validation";

describe("createApiKeySchema", () => {
  it("fails parsing when name is empty string", () => {
    const result = createApiKeySchema.safeParse({ name: "" });
    expect(result.success).toBe(false);
  });

  it("succeeds parsing when name is a valid non-empty string", () => {
    const result = createApiKeySchema.safeParse({ name: "my-key", scope: "user" });
    expect(result.success).toBe(true);
  });

  it("includes custom validation message for empty name", () => {
    const result = createApiKeySchema.safeParse({ name: "", scope: "user" });
    expect(result.success).toBe(false);
    if (!result.success) {
      const messages = result.error.issues.filter((i) => i.path[0] === "name").map((i) => i.message);
      expect(messages).toContain("API key name is required");
    }
  });
});
