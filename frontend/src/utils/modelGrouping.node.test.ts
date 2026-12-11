import { describe, expect, it } from "vitest";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { groupModels } from "./modelGrouping";

function makeModel(id: string, name?: string, model_family?: string, provider?: string): ModelResponse {
  const stem = id
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, "-")
    .replace(/^-+/, "model-");
  return {
    id: trustedWireModelId(id),
    created: 0,
    object: "model",
    owned_by: "",
    name,
    model_family,
    provider,
    canonical_model_key: trustedModelAnnotationKey(`mk1:${stem}:aaaaaaaa`),
    model_match_key: trustedModelMatchKey(`mm1:${stem}`),
  };
}

const sampleModels: ModelResponse[] = [
  makeModel("gemma-4-12b:Q4_K_M (thinking off)"),
  makeModel("gemma-4-31b/it:Q4_K_M"),
  makeModel("gemma-4-31b/it:Q4_K_M (variant)"),
  makeModel("qwen3-vl-32b/instruct:Q4_K_M"),
  makeModel("deepseek-r1-distill-qwen-32b/distill:Q4_K_M (Fast)"),
  makeModel("qwen3-30b/instruct:Q4_K_M"),
];

describe("groupModels — groupingMode: none", () => {
  it("returns single group with all models", () => {
    const groups = groupModels(sampleModels, "none");
    expect(groups).toHaveLength(1);
    expect(groups[0].key).toBe("");
    expect(groups[0].label).toBe("");
    expect(groups[0].models).toHaveLength(sampleModels.length);
  });
});

describe("groupModels — groupingMode: provider", () => {
  it("groups by provider prefix", () => {
    const models = [
      makeModel("hostA/gemma-4-12b:Q4_K_M"),
      makeModel("hostA/qwen3-30b:Q4_K_M"),
      makeModel("hostB/deepseek:Q4_K_M"),
    ];
    const groups = groupModels(models, "provider");
    expect(groups.map((g) => g.key).sort()).toEqual(["hostA", "hostB"]);
    const hostAGroup = groups.find((g) => g.key === "hostA");
    expect(hostAGroup?.models).toHaveLength(2);
  });
});

describe("groupModels — model_family field", () => {
  it("uses provider field when groupingMode is provider", () => {
    const models = [
      makeModel("primary/gemma-4-31b/it:Q4_K_M", undefined, "gemma-4-31b", "primary"),
      makeModel("primary/gemma-4-12b:Q4_K_M", undefined, "gemma-4-12b", "primary"),
      makeModel("remote/llama3:Q4_K_M", undefined, "llama3", "remote"),
    ];
    const groups = groupModels(models, "provider");
    expect(groups.map((g) => g.key).sort()).toEqual(["primary", "remote"]);
    expect(groups.find((g) => g.key === "primary")?.models).toHaveLength(2);
  });
});

describe("groupModels — groupingMode: family", () => {
  it("groups by model_family field", () => {
    const models = [
      makeModel("primary/gemma-4-31b/it:Q4_K_M", undefined, "gemma-4", "primary"),
      makeModel("primary/gemma-4-12b:Q4_K_M", undefined, "gemma-4", "primary"),
      makeModel("remote/llama3:Q4_K_M", undefined, "llama3", "remote"),
    ];
    const groups = groupModels(models, "family");
    expect(groups.map((g) => g.key).sort()).toEqual(["gemma-4", "llama3"]);
    expect(groups.find((g) => g.key === "gemma-4")?.models).toHaveLength(2);
  });

  it("falls back to model id when model_family is missing", () => {
    const models = [makeModel("standalone-model:Q4_K_M")];
    const groups = groupModels(models, "family");
    expect(groups.map((g) => g.key)).toEqual(["standalone-model:Q4_K_M"]);
  });
});

describe("groupModels — group ordering", () => {
  it("returns groups sorted alphabetically by key (provider mode)", () => {
    const models = [
      makeModel("hostZ/model-a:Q4", undefined, undefined, "hostZ"),
      makeModel("hostA/model-b:Q4", undefined, undefined, "hostA"),
      makeModel("hostM/model-c:Q4", undefined, undefined, "hostM"),
    ];
    const groups = groupModels(models, "provider");
    expect(groups.map((g) => g.key)).toEqual(["hostA", "hostM", "hostZ"]);
  });
});

describe("groupModels — edge cases", () => {
  it("returns empty array for empty input", () => {
    expect(groupModels([], "provider")).toEqual([]);
  });

  it("preserves original model order within each group", () => {
    const models = [makeModel("gemma-4-31b/it:Q4_K_M"), makeModel("gemma-4-31b/it:Q4_K_M (variant)")];
    const groups = groupModels(models, "provider");
    expect(groups[0].models[0].id).toBe("gemma-4-31b/it:Q4_K_M");
    expect(groups[0].models[1].id).toBe("gemma-4-31b/it:Q4_K_M (variant)");
  });
});
