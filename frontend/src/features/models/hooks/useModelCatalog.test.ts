import { renderHook, waitFor } from "@testing-library/react";
import { act, createElement, type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ModelCatalog } from "@/types/api/types.gen";
import {
  trustedModelAnnotationKey,
  trustedModelLabelGroupId,
  trustedModelLabelId,
  trustedModelMatchKey,
  trustedProviderId,
  trustedWireModelId,
} from "@/types/semantic-types.gen";
import { buildModelCatalogViewModel, ModelCatalogProvider, useModelCatalog } from "./useModelCatalog";

const mockListModelCatalog = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  listModelCatalogApiModelsCatalogGet: (...args: unknown[]) => mockListModelCatalog(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("buildModelCatalogViewModel", () => {
  it("resolves annotation labels and provider display names from generated catalog data", () => {
    const brokenProviderId = trustedProviderId("broken");
    const openaiProviderId = trustedProviderId("openai");
    const catalog: ModelCatalog = {
      label_definitions: [
        {
          label_id: trustedModelLabelId("ml_fast01"),
          name: "Fast",
          group_id: trustedModelLabelGroupId("mlg_speed1"),
        },
      ],
      label_group_definitions: [{ group_id: trustedModelLabelGroupId("mlg_speed1"), name: "Speed", color: "#2563eb" }],
      label_usage_counts: [{ label_id: trustedModelLabelId("ml_fast01"), count: 1 }],
      partial_errors: [{ provider_id: brokenProviderId, message: "Provider is inactive" }],
      annotation_merge_candidates: [
        {
          source_canonical_model_key: trustedModelAnnotationKey("mk1:gpt-4o:aaaaaaaaaaaa"),
          target_canonical_model_key: trustedModelAnnotationKey("mk1:gpt-4o-mini:bbbbbbbbbbbb"),
          source_model_match_key: trustedModelMatchKey("mm1:gpt-4o"),
          target_model_match_key: trustedModelMatchKey("mm1:gpt-4o"),
          source_display_name: "Daily",
          target_display_name: "gpt-4o-mini",
          reason: "same_match_key",
          confidence: "high",
        },
      ],
      items: [
        {
          canonical_model_key: trustedModelAnnotationKey("mk1:gpt-4o:aaaaaaaaaaaa"),
          model_match_key: trustedModelMatchKey("mm1:gpt-4o"),
          display_name: "Daily",
          available: true,
          annotation: {
            alias: "Daily",
            notes: "fast enough",
            label_ids: [trustedModelLabelId("ml_fast01")],
            favorite: true,
          },
          provider_appearances: [
            {
              provider_id: openaiProviderId,
              provider_name: "OpenAI",
              wire_model_id: trustedWireModelId("openai/gpt-4o"),
              provider_local_id: "gpt-4o",
              available: true,
              running: false,
              supports_management: true,
              model_match_key: trustedModelMatchKey("mm1:gpt-4o"),
            },
          ],
        },
      ],
    };

    const viewModel = buildModelCatalogViewModel(catalog);

    expect(viewModel.items[0]).toMatchObject({
      canonicalModelKey: trustedModelAnnotationKey("mk1:gpt-4o:aaaaaaaaaaaa"),
      modelMatchKey: trustedModelMatchKey("mm1:gpt-4o"),
      displayName: "Daily",
      available: true,
      providerNames: ["OpenAI"],
    });
    expect(viewModel.items[0].labels).toEqual([
      { label_id: trustedModelLabelId("ml_fast01"), name: "Fast", group_id: trustedModelLabelGroupId("mlg_speed1") },
    ]);
    expect(viewModel.labelGroupDefinitions).toEqual([
      { group_id: trustedModelLabelGroupId("mlg_speed1"), name: "Speed", color: "#2563eb" },
    ]);
    expect(viewModel.partialErrors).toEqual([{ provider_id: brokenProviderId, message: "Provider is inactive" }]);
    expect(viewModel.annotationMergeCandidates).toHaveLength(1);
  });

  it("ignores stale label ids that have no definition", () => {
    const catalog: ModelCatalog = {
      items: [
        {
          canonical_model_key: trustedModelAnnotationKey("mk1:saved-only:aaaaaaaaaaaa"),
          model_match_key: trustedModelMatchKey("mm1:saved-only"),
          display_name: "saved only",
          available: false,
          annotation: {
            label_ids: [trustedModelLabelId("ml_stale1")],
          },
        },
      ],
    };

    expect(buildModelCatalogViewModel(catalog).items[0].labels).toEqual([]);
  });
});

describe("ModelCatalogProvider", () => {
  const wrapper = ({ children }: { children: ReactNode }) => createElement(ModelCatalogProvider, null, children);

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("loads the catalog on mount and exposes refreshCatalog", async () => {
    const catalog: ModelCatalog = {
      items: [
        {
          canonical_model_key: trustedModelAnnotationKey("mk1:loaded:aaaaaaaaaaaa"),
          model_match_key: trustedModelMatchKey("mm1:loaded"),
          display_name: "loaded",
          available: true,
        },
      ],
      label_definitions: [],
      label_group_definitions: [],
      label_usage_counts: [],
      partial_errors: [],
      annotation_merge_candidates: [],
    };
    mockListModelCatalog.mockResolvedValueOnce({ data: catalog });

    const { result } = renderHook(() => useModelCatalog(), { wrapper });

    expect(result.current.isLoading).toBe(true);
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(mockListModelCatalog).toHaveBeenCalledWith({ client: { name: "api-client" } });
    expect(result.current.error).toBeNull();
    expect(result.current.viewModel.items[0]).toMatchObject({
      canonicalModelKey: trustedModelAnnotationKey("mk1:loaded:aaaaaaaaaaaa"),
      displayName: "loaded",
    });

    mockListModelCatalog.mockResolvedValueOnce({ data: undefined });
    await act(async () => {
      await result.current.refreshCatalog();
    });

    await waitFor(() => expect(result.current.catalog.items).toEqual([]));
    expect(result.current.viewModel.items).toEqual([]);
  });

  it("stores fetch errors and resets the catalog to empty", async () => {
    const error = new Error("catalog failed");
    mockListModelCatalog.mockRejectedValueOnce(error);

    const { result } = renderHook(() => useModelCatalog(), { wrapper });

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.error).toBe(error);
    expect(result.current.catalog.items).toEqual([]);
    expect(result.current.viewModel.items).toEqual([]);
  });

  it("throws when useModelCatalog is called outside the provider", () => {
    expect(() => renderHook(() => useModelCatalog())).toThrow(
      "useModelCatalog must be used within ModelCatalogProvider",
    );
  });
});
