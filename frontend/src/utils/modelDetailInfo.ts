import type { ProviderType } from "@/types/api/contracts.gen";
import type {
  ContextWindowSource,
  InputLimitSource,
  ModelCapabilities,
  ModelCatalogItem,
  ModelResponse,
} from "@/types/api/types.gen";
import type { ByteSize, ProviderId, TokenCount } from "@/types/semantic-types.gen";

/** Info-panel shape buildable from both chat (`ModelResponse`) and Model Library (`ModelCatalogItem`) sources. */
export type ModelDetailInfo = {
  providerId?: ProviderId;
  providerNames: string[];
  providerTypes: ProviderType[];
  modelFamily: string | null;
  estimatedVramBytes: ByteSize | null;
  fileSizeBytes: ByteSize | null;
  capabilities: ModelCapabilities | undefined;
  contextWindowTokens?: TokenCount | null;
  contextWindowSource?: ContextWindowSource | null;
  inputLimitTokens?: TokenCount | null;
  inputLimitSource?: InputLimitSource | null;
};

export function modelDetailInfoFromChatModel(model: ModelResponse | null | undefined): ModelDetailInfo | null {
  if (!model) return null;
  return {
    ...(model.provider_id ? { providerId: model.provider_id } : {}),
    providerNames: model.provider_name ? [model.provider_name] : model.provider ? [model.provider] : [],
    providerTypes: model.provider_type ? [model.provider_type] : [],
    modelFamily: model.model_family ?? null,
    estimatedVramBytes: model.estimated_vram_bytes ?? null,
    fileSizeBytes: model.file_size_bytes ?? null,
    capabilities: model.capabilities,
    contextWindowTokens: model.context_window_tokens ?? null,
    contextWindowSource: model.context_window_source ?? null,
    inputLimitTokens: model.input_limit_tokens ?? null,
    inputLimitSource: model.input_limit_source ?? null,
  };
}

export function modelDetailInfoFromCatalogItem(item: ModelCatalogItem): ModelDetailInfo {
  return {
    providerNames: Array.from(
      new Set(
        (item.provider_appearances ?? []).map((appearance) => appearance.provider_name ?? appearance.provider_id),
      ),
    ),
    providerTypes: Array.from(
      new Set(
        (item.provider_appearances ?? []).flatMap((appearance) =>
          appearance.provider_type ? [appearance.provider_type] : [],
        ),
      ),
    ),
    modelFamily: item.model_family ?? null,
    estimatedVramBytes: item.estimated_vram_bytes ?? null,
    fileSizeBytes: item.file_size_bytes ?? null,
    capabilities: item.capabilities,
    contextWindowTokens: item.context_window_tokens ?? null,
    contextWindowSource: item.context_window_source ?? null,
    inputLimitTokens: item.input_limit_tokens ?? null,
    inputLimitSource: item.input_limit_source ?? null,
  };
}
