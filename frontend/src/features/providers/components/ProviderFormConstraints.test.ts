import { describe, expect, it } from "vitest";
import { createProviderSchema } from "./CreateProviderDialog.form";
import { buildUpdateProviderSchema } from "./EditProviderDialog.form";

const createValues = {
  id: "provider",
  name: "A",
  provider_type: "openai_compatible" as const,
  base_url: "https://example.test/v1",
  api_key: "",
  timeout_seconds: 1,
  stream_first_token_timeout_seconds: 1,
  stream_inter_chunk_timeout_seconds: 1,
  stream_model_load_timeout_seconds: 0,
  model_management_url: "",
  is_active: true,
};

const updateValues = { ...createValues };

describe("provider form request constraints", () => {
  it("keeps inclusive name and request-timeout boundaries for create and update", () => {
    const createSchema = createProviderSchema("chunk timeout exceeds request timeout", "provider type is required");
    const updateSchema = buildUpdateProviderSchema("chunk timeout exceeds request timeout");

    for (const schema of [createSchema, updateSchema]) {
      const values = schema === createSchema ? createValues : updateValues;
      expect(schema.safeParse({ ...values, name: "A" }).success).toBe(true);
      expect(schema.safeParse({ ...values, name: "A".repeat(128) }).success).toBe(true);
      expect(schema.safeParse({ ...values, name: "" }).success).toBe(false);
      expect(schema.safeParse({ ...values, name: "A".repeat(129) }).success).toBe(false);
      expect(schema.safeParse({ ...values, timeout_seconds: 1 }).success).toBe(true);
      expect(schema.safeParse({ ...values, timeout_seconds: 600 }).success).toBe(true);
      expect(schema.safeParse({ ...values, timeout_seconds: 0 }).success).toBe(false);
      expect(schema.safeParse({ ...values, timeout_seconds: 601 }).success).toBe(false);
    }
  });
});
