import type { ProviderType } from "@/types/api/contracts.gen";
import type { ProviderDraftModelTestRequestWritable } from "@/types/api/types.gen";
import type { DurationSeconds, ProviderId } from "@/types/semantic-types.gen";
import { LLAMA_SWAP_PROVIDER_TYPE } from "@/utils/providerPresets";

export interface ProviderDraftFormValues {
  provider_type: ProviderType;
  base_url: string;
  api_key: string;
  timeout_seconds: DurationSeconds;
  model_management_url: string;
  stream_model_load_timeout_seconds: DurationSeconds;
}

export const buildProviderDraftModelTestRequest = (
  values: ProviderDraftFormValues,
  providerId?: ProviderId,
): ProviderDraftModelTestRequestWritable => ({
  provider_type: values.provider_type,
  base_url: values.base_url,
  timeout_seconds: values.timeout_seconds,
  ...(values.api_key.trim() ? { api_key: values.api_key } : {}),
  ...(values.model_management_url.trim() ? { model_management_url: values.model_management_url } : {}),
  ...(values.provider_type === LLAMA_SWAP_PROVIDER_TYPE && {
    stream_model_load_timeout_seconds: values.stream_model_load_timeout_seconds,
  }),
  ...(providerId ? { provider_id: providerId } : {}),
});
