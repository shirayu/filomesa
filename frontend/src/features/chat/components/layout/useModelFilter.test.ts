import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { DEFAULT_CHAT_MODEL_VIEW_SETTINGS } from "@/utils/modelMeta";
import { DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE } from "@/utils/modelSelectorView";
import { type ModelCatalogProps, useModelFilter } from "./useModelFilter";

const model: ModelResponse = {
  id: trustedWireModelId("fixture/model"),
  name: "Fixture model",
  created: 0,
  object: "model",
  owned_by: "fixture",
  provider_name: "Fixture provider",
  model_family: "fixture",
  canonical_model_key: trustedModelAnnotationKey("mk1:fixture-model:aaaaaaaa"),
  model_match_key: trustedModelMatchKey("mm1:fixture-model"),
};

const createCatalog = (sortedModels: ModelResponse[]): ModelCatalogProps => ({
  sortedModels,
  runningModels: new Set(),
  modelLabelDefinitions: [],
  getModelPreference: () => null,
});

const createProps = (sortedModels: ModelResponse[], selectedModel: ModelResponse["id"] | null) => ({
  modelCatalog: createCatalog(sortedModels),
  selectedModel,
  modelFilter: "",
  isPinMarkedModelsFirstEnabled: false,
  currentFilterSortState: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
  effectiveSettings: { ...DEFAULT_CHAT_MODEL_VIEW_SETTINGS, groupingMode: "provider" as const },
});

describe("useModelFilter group initialization", () => {
  it("expands the selected group when selection becomes available after models load", async () => {
    const { result, rerender } = renderHook((props: ReturnType<typeof createProps>) => useModelFilter(props), {
      initialProps: createProps([], null),
    });

    rerender(createProps([model], null));
    await waitFor(() => expect(result.current.collapsedGroups).toEqual(new Set(["Fixture provider"])));

    rerender(createProps([model], model.id));
    await waitFor(() => expect(result.current.collapsedGroups).toEqual(new Set()));
  });

  it("keeps collapsedGroups referentially stable across rerenders when grouping is off", () => {
    const createUngroupedProps = (sortedModels: ModelResponse[]) => ({
      ...createProps(sortedModels, null),
      effectiveSettings: { ...DEFAULT_CHAT_MODEL_VIEW_SETTINGS, groupingMode: "none" as const },
    });

    const { result, rerender } = renderHook((props: ReturnType<typeof createUngroupedProps>) => useModelFilter(props), {
      initialProps: createUngroupedProps([model]),
    });

    const firstCollapsedGroups = result.current.collapsedGroups;
    expect(firstCollapsedGroups).toEqual(new Set());

    // Rerendering with fresh prop objects (as parents typically produce every render) must not
    // create a new collapsedGroups Set when grouping is inactive; otherwise consumers whose
    // effects depend on this value (e.g. useModelSelectVirtualization) re-render in an
    // infinite loop (regression: "Maximum update depth exceeded" on /settings/title-generation).
    for (let i = 0; i < 5; i += 1) {
      rerender(createUngroupedProps([model]));
    }

    expect(result.current.collapsedGroups).toBe(firstCollapsedGroups);
  });
});
