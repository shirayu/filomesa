import { describe, expect, it } from "vitest";
import { buildModelAnnotationKey, buildModelMatchKey } from "@/test/utils/semantic-type-builders";
import { PROVIDER_TYPE } from "@/types/api/contracts.gen";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resolveTitleModelCapabilities } from "./titleModelCapabilities";

const buildModel = (overrides: Partial<ModelResponse>): ModelResponse => ({
  id: trustedWireModelId("title-model"),
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: buildModelAnnotationKey("title-model"),
  model_match_key: buildModelMatchKey("title-model"),
  ...overrides,
});

describe("resolveTitleModelCapabilities", () => {
  it("returns undefined when the model is unknown", () => {
    expect(resolveTitleModelCapabilities(undefined)).toBeUndefined();
  });

  it("treats undeclared reasoning on llama-swap as supported", () => {
    const model = buildModel({
      provider_type: PROVIDER_TYPE.LLAMA_SWAP,
      capabilities: { image_input: "supported", reasoning: "unknown" },
    });

    expect(resolveTitleModelCapabilities(model)).toEqual({ image_input: "supported", reasoning: "supported" });
  });

  it("keeps an explicit unsupported declaration on llama-swap", () => {
    const model = buildModel({
      provider_type: PROVIDER_TYPE.LLAMA_SWAP,
      capabilities: { reasoning: "unsupported" },
    });

    expect(resolveTitleModelCapabilities(model)).toEqual({ reasoning: "unsupported" });
  });

  it("adds the title-only none effort to direct llama.cpp capabilities", () => {
    const model = buildModel({
      provider_type: PROVIDER_TYPE.LLAMA_CPP,
      capabilities: { reasoning: "supported", reasoning_efforts: ["low", "high"] },
    });

    expect(resolveTitleModelCapabilities(model)).toEqual({
      reasoning: "supported",
      reasoning_efforts: ["low", "high", "none"],
    });
  });

  it("keeps direct llama.cpp title reasoning enabled when effort data is unknown", () => {
    const model = buildModel({
      provider_type: PROVIDER_TYPE.LLAMA_CPP,
      capabilities: { reasoning: "unknown" },
    });

    expect(resolveTitleModelCapabilities(model)).toEqual({ reasoning: "supported" });
  });

  it("keeps the title-only none effort when llama-swap reports a different list", () => {
    const model = buildModel({
      provider_type: PROVIDER_TYPE.LLAMA_SWAP,
      capabilities: { reasoning: "supported", reasoning_efforts: ["low"] },
    });

    expect(resolveTitleModelCapabilities(model)).toEqual({
      reasoning: "supported",
      reasoning_efforts: ["low", "none"],
    });
  });

  it("does not change capabilities of other providers", () => {
    const model = buildModel({
      provider_type: PROVIDER_TYPE.OPENAI_COMPATIBLE,
      capabilities: { reasoning: "unknown" },
    });

    expect(resolveTitleModelCapabilities(model)).toEqual({ reasoning: "unknown" });
  });
});
