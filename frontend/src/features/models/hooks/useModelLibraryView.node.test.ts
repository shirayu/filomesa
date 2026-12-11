import { describe, expect, it } from "vitest";
import type { ModelCatalogViewItem } from "@/features/models/hooks/useModelCatalog";
import type { ModelLibraryFilters } from "@/features/models/hooks/useModelLibraryView";
import type { ModelLabelDefinition } from "@/types/api/types.gen";
import {
  trustedModelAnnotationKey,
  trustedModelLabelId,
  trustedModelMatchKey,
  trustedProviderId,
  trustedWireModelId,
} from "@/types/semantic-types.gen";
import { buildLabelUsageMap, buildModelLibraryItems, buildProviderOptions } from "./useModelLibraryView";

const fastLabelId = trustedModelLabelId("ml_fast");
const draftLabelId = trustedModelLabelId("ml_draft");
const openaiProviderId = trustedProviderId("openai");

const baseFilters: ModelLibraryFilters = {
  query: "",
  labelId: "all",
  provider: "all",
  annotation: "all",
  sort: "name",
};

const item = ({
  displayName,
  ...overrides
}: Partial<ModelCatalogViewItem> & Pick<ModelCatalogViewItem, "displayName">): ModelCatalogViewItem => ({
  canonicalModelKey: trustedModelAnnotationKey(`mk1:${displayName}:aaaaaaaaaaaa`),
  modelMatchKey: trustedModelMatchKey(`mm1:${displayName}`),
  displayName,
  available: true,
  annotation: null,
  labels: [],
  providerAppearances: [
    {
      provider_id: openaiProviderId,
      provider_name: "OpenAI",
      wire_model_id: trustedWireModelId(`openai/${displayName}`),
      provider_local_id: displayName,
      available: true,
      running: false,
      supports_management: true,
      model_match_key: trustedModelMatchKey(`mm1:${displayName}`),
    },
  ],
  providerNames: ["OpenAI"],
  source: {
    canonical_model_key: trustedModelAnnotationKey(`mk1:${displayName}:aaaaaaaaaaaa`),
    model_match_key: trustedModelMatchKey(`mm1:${displayName}`),
    display_name: displayName,
    available: true,
    provider_appearances: [
      {
        provider_id: openaiProviderId,
        provider_name: "OpenAI",
        wire_model_id: trustedWireModelId(`openai/${displayName}`),
        provider_local_id: displayName,
        available: true,
        running: false,
        supports_management: true,
        model_match_key: trustedModelMatchKey(`mm1:${displayName}`),
      },
    ],
  },
  ...overrides,
});

describe("buildModelLibraryItems", () => {
  it("filters by management metadata without excluding unavailable or stopped models", () => {
    const fastLabel: ModelLabelDefinition = { label_id: fastLabelId, name: "Fast" };
    const items = [
      item({
        displayName: "daily",
        available: false,
        annotation: { alias: "Daily", notes: "coding model", label_ids: [fastLabelId], favorite: true },
        labels: [fastLabel],
        providerAppearances: [
          {
            provider_id: openaiProviderId,
            provider_name: "OpenAI",
            wire_model_id: trustedWireModelId("openai/daily"),
            provider_local_id: "daily",
            available: false,
            running: false,
            model_match_key: trustedModelMatchKey("mm1:daily"),
          },
        ],
        providerNames: ["OpenAI"],
        source: {
          canonical_model_key: trustedModelAnnotationKey("mk1:daily:aaaaaaaaaaaa"),
          model_match_key: trustedModelMatchKey("mm1:daily"),
          display_name: "daily",
          available: false,
          provider_appearances: [
            {
              provider_id: openaiProviderId,
              provider_name: "OpenAI",
              wire_model_id: trustedWireModelId("openai/daily"),
              provider_local_id: "daily",
              available: false,
              running: false,
              model_match_key: trustedModelMatchKey("mm1:daily"),
            },
          ],
        },
      }),
      item({ displayName: "archived", available: false, providerNames: ["Local"] }),
    ];

    const result = buildModelLibraryItems(items, {
      ...baseFilters,
      query: "coding",
      labelId: fastLabelId,
      provider: "OpenAI",
      annotation: "annotated",
    });

    expect(result.map((model) => model.displayName)).toEqual(["daily"]);
  });

  it("sorts favorites before regular models", () => {
    const items = [item({ displayName: "plain" }), item({ displayName: "favorite", annotation: { favorite: true } })];

    expect(buildModelLibraryItems(items, { ...baseFilters, sort: "favorite" })[0].displayName).toBe("favorite");
  });
});

describe("model library option builders", () => {
  it("builds provider options and label usage counts", () => {
    const labels: ModelLabelDefinition[] = [
      { label_id: fastLabelId, name: "Fast" },
      { label_id: draftLabelId, name: "Draft" },
    ];
    const items = [
      item({
        displayName: "a",
        labels: [labels[0]],
        annotation: { label_ids: [fastLabelId] },
        providerNames: ["Local"],
      }),
      item({
        displayName: "b",
        labels: labels,
        annotation: { label_ids: [fastLabelId, draftLabelId] },
        providerNames: ["OpenAI", "Local"],
      }),
    ];

    expect(buildProviderOptions(items)).toEqual(["Local", "OpenAI"]);
    expect(buildLabelUsageMap(labels, items).get(fastLabelId)).toBe(2);
    expect(buildLabelUsageMap(labels, items).get(draftLabelId)).toBe(1);
  });
});
