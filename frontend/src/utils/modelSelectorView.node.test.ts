import { describe, expect, it } from "vitest";
import type { ModelResponse, ModelSetting } from "@/types/api/types.gen";
import {
  type ModelAnnotationKey,
  trustedModelAnnotationKey,
  trustedModelLabelId,
  trustedModelMatchKey,
  trustedProviderId,
  trustedWireModelId,
} from "@/types/semantic-types.gen";
import { DEFAULT_CHAT_MODEL_VIEW_SETTINGS } from "./modelMeta";
import { gibToBytes } from "./modelSelectorStorage";
import {
  applyModelSelectorView,
  buildModelSelectorFacets,
  DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
  type ModelSelectorFilterSortState,
} from "./modelSelectorView";

const fastLabelId = trustedModelLabelId("ml_fast01");
const codingLabelId = trustedModelLabelId("ml_coding1");

function makeModel(id: string, overrides: Partial<ModelResponse> = {}): ModelResponse {
  const stem = id
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, "-")
    .replace(/^-+/, "model-");
  return {
    id: trustedWireModelId(id),
    created: 0,
    object: "model",
    owned_by: "test",
    canonical_model_key: trustedModelAnnotationKey(`mk1:${stem}:aaaaaaaa`),
    model_match_key: trustedModelMatchKey(`mm1:${stem}`),
    ...overrides,
  };
}

const models = [
  makeModel("openai/gpt-4o", {
    name: "GPT 4o",
    provider: "openai",
    provider_id: trustedProviderId("openai"),
    provider_name: "OpenAI",
    model_family: "gpt-4o",
    estimated_vram_bytes: gibToBytes(4.0),
    capabilities: { image_input: "supported", image_output: "supported", reasoning: "supported" },
    supports_model_management: true,
  }),
  makeModel("local/qwen3-30b:Q4_K_M", {
    name: "Qwen",
    provider: "local",
    provider_id: trustedProviderId("local"),
    provider_name: "Local",
    model_family: "qwen3-30b",
    estimated_vram_bytes: gibToBytes(18.8),
    capabilities: { image_input: "unsupported", image_output: "unknown", reasoning: "supported" },
    supports_model_management: true,
  }),
  makeModel("remote/deepseek-r1", {
    name: "DeepSeek",
    provider: "remote",
    provider_id: trustedProviderId("remote"),
    provider_name: "Remote",
    model_family: "deepseek-r1",
    estimated_vram_bytes: gibToBytes(22.5),
    capabilities: { image_input: "supported", image_output: "unsupported", reasoning: "unknown" },
    supports_model_management: false,
  }),
];

const preferences = new Map<ModelAnnotationKey, ModelSetting>([
  [models[0].canonical_model_key, { alias: "Daily", label_ids: [fastLabelId], favorite: true }],
  [models[1].canonical_model_key, { notes: "coding model", label_ids: [codingLabelId] }],
]);

const getModelPreference = (key: ModelAnnotationKey) => preferences.get(key) ?? null;

function applyState(patch: Partial<Omit<ModelSelectorFilterSortState, "version">>) {
  return applyModelSelectorView({
    models,
    filterText: "",
    settings: DEFAULT_CHAT_MODEL_VIEW_SETTINGS,
    state: { ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE, ...patch },
    runningModels: new Set([models[1].id]),
    getModelPreference,
    labelDefinitions: [
      { label_id: fastLabelId, name: "Fast" },
      { label_id: codingLabelId, name: "Coding" },
    ],
  });
}

describe("applyModelSelectorView", () => {
  it("filters by provider, capability, running state, size, and labels", () => {
    expect(applyState({ providerId: trustedProviderId("openai") }).map((model) => model.id)).toEqual([models[0].id]);
    expect(applyState({ capabilityFilter: "image_input" }).map((model) => model.id)).toEqual([
      models[0].id,
      models[2].id,
    ]);
    expect(applyState({ capabilityFilter: "image_output" }).map((model) => model.id)).toEqual([models[0].id]);
    expect(applyState({ runningFilter: "running" }).map((model) => model.id)).toEqual([models[1].id]);
    expect(
      applyState({ sizeRange: { minBytes: gibToBytes(20), maxBytes: gibToBytes(64) } }).map((model) => model.id),
    ).toEqual([models[2].id]);
    expect(applyState({ labelFilterMode: "specific", labelId: codingLabelId }).map((model) => model.id)).toEqual([
      models[1].id,
    ]);
  });

  it("filters by reasoning support regardless of metadata mode", () => {
    const supportedReasoningModel = makeModel("remote/reasoning-supported", {
      capabilities: { reasoning: "supported" },
    });
    const result = applyModelSelectorView({
      models: [...models, supportedReasoningModel],
      filterText: "",
      settings: DEFAULT_CHAT_MODEL_VIEW_SETTINGS,
      state: { ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE, capabilityFilter: "reasoning_enabled" },
      runningModels: new Set(),
      getModelPreference,
    });

    expect(result.map((model) => model.id)).toEqual([models[0].id, models[1].id, supportedReasoningModel.id]);
  });

  it("filters decision-output models by the decision_output capability", () => {
    const decisionModel = makeModel("remote/decision-supported", {
      capabilities: { decision_output: "supported" },
    });
    const result = applyModelSelectorView({
      models: [...models, decisionModel],
      filterText: "",
      settings: DEFAULT_CHAT_MODEL_VIEW_SETTINGS,
      state: { ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE, capabilityFilter: "decision_output" },
      runningModels: new Set(),
      getModelPreference,
    });

    expect(result.map((model) => model.id)).toEqual([decisionModel.id]);
  });

  it("includes or excludes unknown-size models via includeUnknownSize", () => {
    const unknownSizeModel = makeModel("remote/no-size-model", {
      name: "No Size",
      provider: "remote",
      provider_id: trustedProviderId("remote"),
      provider_name: "Remote",
    });
    const result = applyModelSelectorView({
      models: [...models, unknownSizeModel],
      filterText: "",
      settings: DEFAULT_CHAT_MODEL_VIEW_SETTINGS,
      state: {
        ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
        sizeRange: { minBytes: gibToBytes(0), maxBytes: gibToBytes(64) },
      },
      runningModels: new Set(),
      getModelPreference,
    });
    expect(result.map((model) => model.id)).toContain(unknownSizeModel.id);

    const excluded = applyModelSelectorView({
      models: [...models, unknownSizeModel],
      filterText: "",
      settings: DEFAULT_CHAT_MODEL_VIEW_SETTINGS,
      state: { ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE, includeUnknownSize: false },
      runningModels: new Set(),
      getModelPreference,
    });
    expect(excluded.map((model) => model.id)).not.toContain(unknownSizeModel.id);
  });

  it("matches text against alias, notes, provider, family, and label names", () => {
    const result = applyModelSelectorView({
      models,
      filterText: "daily fast",
      settings: DEFAULT_CHAT_MODEL_VIEW_SETTINGS,
      state: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
      runningModels: new Set(),
      getModelPreference,
      labelDefinitions: [{ label_id: fastLabelId, name: "Fast" }],
    });

    expect(result.map((model) => model.id)).toEqual([models[0].id]);
  });

  it("sorts by favorite and size while preserving stable fallback order", () => {
    expect(applyState({ sortMode: "favorite" }).map((model) => model.id)[0]).toBe(models[0].id);
    expect(applyState({ sortMode: "size_desc" }).map((model) => model.id)[0]).toBe(models[2].id);
  });
});

describe("buildModelSelectorFacets", () => {
  it("builds provider and label options from models and annotations", () => {
    const fastLabel = { label_id: fastLabelId, name: "Fast" };
    const codingLabel = { label_id: codingLabelId, name: "Coding" };
    const facets = buildModelSelectorFacets(models, getModelPreference, [fastLabel, codingLabel]);

    expect(facets.providers.map((option) => option.value)).toEqual(["local", "openai", "remote"]);
    expect(facets.labels).toEqual([
      { value: codingLabelId, label: "Coding", labelDefinition: codingLabel },
      { value: fastLabelId, label: "Fast", labelDefinition: fastLabel },
    ]);
  });
});
