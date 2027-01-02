import { describe, expect, it } from "vitest";
import type { ModelCatalogViewItem } from "@/features/models/hooks/useModelCatalog";
import type { ModelLibraryFilters } from "@/features/models/hooks/useModelLibraryView";
import type { ModelLabelDefinition } from "@/types/api/types.gen";
import {
  trustedByteSize,
  trustedModelAnnotationKey,
  trustedModelLabelId,
  trustedModelMatchKey,
  trustedProviderId,
  trustedTokenCount,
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

  it("sorts comparable catalog metadata numerically and keeps missing values last", () => {
    const small = item({
      displayName: "small",
      source: {
        ...item({ displayName: "small" }).source,
        estimated_vram_bytes: trustedByteSize(2_000_000),
        file_size_bytes: trustedByteSize(1_000_000),
        context_window_tokens: trustedTokenCount(8_000),
        model_family: "Alpha",
      },
    });
    const large = item({
      displayName: "large",
      source: {
        ...item({ displayName: "large" }).source,
        estimated_vram_bytes: trustedByteSize(8_000_000),
        file_size_bytes: trustedByteSize(4_000_000),
        context_window_tokens: trustedTokenCount(32_000),
        model_family: "Zeta",
      },
    });
    const unknown = item({ displayName: "unknown" });

    expect(
      buildModelLibraryItems([large, unknown, small], { ...baseFilters, sort: "size" }).map(
        (entry) => entry.displayName,
      ),
    ).toEqual(["small", "large", "unknown"]);
    expect(
      buildModelLibraryItems([large, unknown, small], { ...baseFilters, sort: "context" }).map(
        (entry) => entry.displayName,
      ),
    ).toEqual(["small", "large", "unknown"]);
    expect(
      buildModelLibraryItems([large, unknown, small], { ...baseFilters, sort: "family" }).map(
        (entry) => entry.displayName,
      ),
    ).toEqual(["small", "large", "unknown"]);
  });

  it("sorts models by their directional capability support", () => {
    const capable = item({
      displayName: "capable",
      source: { ...item({ displayName: "capable" }).source, capabilities: { image_input: "supported" } },
    });
    const unknown = item({ displayName: "unknown" });
    const unsupported = item({
      displayName: "unsupported",
      source: { ...item({ displayName: "unsupported" }).source, capabilities: { image_input: "unsupported" } },
    });

    expect(
      buildModelLibraryItems([unsupported, unknown, capable], { ...baseFilters, sort: "capabilities" }).map(
        (entry) => entry.displayName,
      ),
    ).toEqual(["capable", "unknown", "unsupported"]);
  });

  it("sorts missing capability metadata with unknown support", () => {
    const missing = item({
      displayName: "missing",
      source: {
        ...item({ displayName: "missing" }).source,
        capabilities: { audio_input: "unknown", image_output: "unknown", audio_output: "unknown" },
      },
    });
    const unknown = item({
      displayName: "unknown",
      source: {
        ...item({ displayName: "unknown" }).source,
        capabilities: {
          image_input: "unknown",
          audio_input: "unknown",
          image_output: "unknown",
          audio_output: "unknown",
        },
      },
    });
    const unsupported = item({
      displayName: "unsupported",
      source: {
        ...item({ displayName: "unsupported" }).source,
        capabilities: {
          image_input: "unsupported",
          audio_input: "unknown",
          image_output: "unknown",
          audio_output: "unknown",
        },
      },
    });

    expect(
      buildModelLibraryItems([unsupported, unknown, missing], { ...baseFilters, sort: "capabilities" }).map(
        (entry) => entry.displayName,
      ),
    ).toEqual(["missing", "unknown", "unsupported"]);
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
