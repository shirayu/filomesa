import { describe, expect, it } from "vitest";
import type { ModelCatalogItem, ModelResponse } from "@/types/api/types.gen";
import {
  trustedByteSize,
  trustedModelAnnotationKey,
  trustedModelMatchKey,
  trustedProviderId,
  trustedTokenCount,
  trustedWireModelId,
} from "@/types/semantic-types.gen";
import { modelDetailInfoFromCatalogItem, modelDetailInfoFromChatModel } from "./modelDetailInfo";

const canonicalModelKey = trustedModelAnnotationKey("mk1:model:aaaaaaaaaaaa");
const modelMatchKey = trustedModelMatchKey("mm1:model");
const ollamaProviderId = trustedProviderId("ollama");
const lmstudioProviderId = trustedProviderId("lmstudio");
const noNameProviderId = trustedProviderId("no-name-provider");

describe("modelDetailInfoFromChatModel", () => {
  it("returns null when model is null or undefined", () => {
    expect(modelDetailInfoFromChatModel(null)).toBeNull();
    expect(modelDetailInfoFromChatModel(undefined)).toBeNull();
  });

  it("prefers provider_name over provider", () => {
    const model: ModelResponse = {
      id: trustedWireModelId("model-id"),
      created: 0,
      object: "model",
      owned_by: "owner",
      provider: "ollama",
      provider_id: ollamaProviderId,
      provider_name: "Ollama",
      provider_type: "llama_swap",
      capabilities: { reasoning: "unsupported" },
      canonical_model_key: canonicalModelKey,
      model_match_key: modelMatchKey,
    };
    expect(modelDetailInfoFromChatModel(model)).toMatchObject({
      providerId: ollamaProviderId,
      providerNames: ["Ollama"],
      providerTypes: ["llama_swap"],
    });
  });

  it("falls back to provider when provider_name is absent", () => {
    const model: ModelResponse = {
      id: trustedWireModelId("model-id"),
      created: 0,
      object: "model",
      owned_by: "owner",
      provider: "ollama",
      canonical_model_key: canonicalModelKey,
      model_match_key: modelMatchKey,
    };
    expect(modelDetailInfoFromChatModel(model)?.providerNames).toEqual(["ollama"]);
  });

  it("maps model_family, estimated_vram_bytes, and file_size_bytes", () => {
    const model: ModelResponse = {
      id: trustedWireModelId("model-id"),
      created: 0,
      object: "model",
      owned_by: "owner",
      model_family: "gemma",
      estimated_vram_bytes: trustedByteSize(1024),
      file_size_bytes: trustedByteSize(2048),
      context_window_tokens: trustedTokenCount(32768),
      context_window_source: "configured",
      input_limit_tokens: trustedTokenCount(8192),
      input_limit_source: "litellm_catalog",
      canonical_model_key: canonicalModelKey,
      model_match_key: modelMatchKey,
    };
    const info = modelDetailInfoFromChatModel(model);
    expect(info?.modelFamily).toBe("gemma");
    expect(info?.estimatedVramBytes).toBe(1024);
    expect(info?.fileSizeBytes).toBe(2048);
    expect(info?.contextWindowTokens).toBe(32768);
    expect(info?.contextWindowSource).toBe("configured");
    expect(info?.inputLimitTokens).toBe(8192);
    expect(info?.inputLimitSource).toBe("litellm_catalog");
  });
});

describe("modelDetailInfoFromCatalogItem", () => {
  it("aggregates unique provider names from provider_appearances", () => {
    const item: ModelCatalogItem = {
      canonical_model_key: canonicalModelKey,
      model_match_key: modelMatchKey,
      display_name: "model",
      available: true,
      provider_appearances: [
        {
          provider_id: ollamaProviderId,
          provider_name: "Ollama",
          provider_type: "llama_swap",
          wire_model_id: trustedWireModelId("ollama/model"),
          provider_local_id: "model",
          model_match_key: modelMatchKey,
        },
        {
          provider_id: lmstudioProviderId,
          provider_name: "Ollama",
          provider_type: "openai_compatible",
          wire_model_id: trustedWireModelId("lmstudio/model"),
          provider_local_id: "model",
          model_match_key: modelMatchKey,
        },
        {
          provider_id: noNameProviderId,
          wire_model_id: trustedWireModelId("no-name-provider/model"),
          provider_local_id: "model",
          model_match_key: modelMatchKey,
        },
      ],
    };
    expect(modelDetailInfoFromCatalogItem(item).providerNames).toEqual(["Ollama", "no-name-provider"]);
    expect(modelDetailInfoFromCatalogItem(item).providerTypes).toEqual(["llama_swap", "openai_compatible"]);
  });

  it("uses the catalog item's aggregated model_family, estimated_vram_bytes, and file_size_bytes", () => {
    const item: ModelCatalogItem = {
      canonical_model_key: canonicalModelKey,
      model_match_key: modelMatchKey,
      display_name: "model",
      available: true,
      model_family: "gemma",
      estimated_vram_bytes: trustedByteSize(2048),
      file_size_bytes: trustedByteSize(4096),
      capabilities: { reasoning: "supported" },
    };
    const info = modelDetailInfoFromCatalogItem(item);
    expect(info.modelFamily).toBe("gemma");
    expect(info.estimatedVramBytes).toBe(2048);
    expect(info.fileSizeBytes).toBe(4096);
    expect(info.capabilities?.reasoning).toBe("supported");
  });

  it("returns null family/size and empty provider names when absent", () => {
    const item: ModelCatalogItem = {
      canonical_model_key: canonicalModelKey,
      model_match_key: modelMatchKey,
      display_name: "model",
      available: true,
    };
    const info = modelDetailInfoFromCatalogItem(item);
    expect(info.providerNames).toEqual([]);
    expect(info.modelFamily).toBeNull();
    expect(info.estimatedVramBytes).toBeNull();
    expect(info.fileSizeBytes).toBeNull();
  });
});
