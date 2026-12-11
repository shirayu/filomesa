import { z } from "zod";
import { PROVIDER_DEFAULTS, PROVIDER_REQUEST_CONSTRAINTS } from "@/types/api/contracts.gen";
import type { ProviderResponse, UpdateProviderRequestWritable } from "@/types/api/types.gen";
import { zProviderType } from "@/types/api/zod.gen";
import { parseDurationSeconds } from "@/types/semantic-types.gen";
import { DEFAULT_PROVIDER_TYPE, LLAMA_SWAP_PROVIDER_TYPE } from "@/utils/providerPresets";

export const buildUpdateProviderSchema = (chunkTimeoutError: string) =>
  z
    .object({
      name: z
        .string()
        .min(PROVIDER_REQUEST_CONSTRAINTS.name.minLength, "Display name is required")
        .max(PROVIDER_REQUEST_CONSTRAINTS.name.maxLength),
      provider_type: zProviderType,
      base_url: z.string().url("Must be a valid URL"),
      api_key: z.string(),
      timeout_seconds: z
        .number()
        .int()
        .min(PROVIDER_REQUEST_CONSTRAINTS.timeout_seconds.min)
        .max(PROVIDER_REQUEST_CONSTRAINTS.timeout_seconds.max),
      stream_first_token_timeout_seconds: z.number().int().min(1),
      stream_inter_chunk_timeout_seconds: z.number().int().min(1),
      stream_model_load_timeout_seconds: z.number().int().min(0),
      model_management_url: z.string(),
      is_active: z.boolean(),
    })
    .superRefine((data, context) => {
      if (data.stream_inter_chunk_timeout_seconds > data.timeout_seconds) {
        context.addIssue({
          code: "custom",
          path: ["stream_inter_chunk_timeout_seconds"],
          message: chunkTimeoutError,
        });
      }
    });

export type UpdateProviderFormData = z.infer<ReturnType<typeof buildUpdateProviderSchema>>;

export const getEmptyProviderFormValues = (): UpdateProviderFormData => ({
  name: "",
  provider_type: DEFAULT_PROVIDER_TYPE,
  base_url: "",
  api_key: "",
  timeout_seconds: parseDurationSeconds(PROVIDER_DEFAULTS.timeout_seconds),
  stream_first_token_timeout_seconds: parseDurationSeconds(PROVIDER_DEFAULTS.stream_first_token_timeout_seconds),
  stream_inter_chunk_timeout_seconds: parseDurationSeconds(PROVIDER_DEFAULTS.stream_inter_chunk_timeout_seconds),
  stream_model_load_timeout_seconds: parseDurationSeconds(PROVIDER_DEFAULTS.stream_model_load_timeout_seconds),
  model_management_url: "",
  is_active: PROVIDER_DEFAULTS.is_active,
});

export const buildProviderFormValues = (provider: ProviderResponse): UpdateProviderFormData => ({
  name: provider.name,
  provider_type: provider.provider_type,
  base_url: provider.base_url,
  api_key: "",
  timeout_seconds: parseDurationSeconds(provider.timeout_seconds ?? PROVIDER_DEFAULTS.timeout_seconds),
  stream_first_token_timeout_seconds: parseDurationSeconds(
    provider.stream_first_token_timeout_seconds ?? PROVIDER_DEFAULTS.stream_first_token_timeout_seconds,
  ),
  stream_inter_chunk_timeout_seconds: parseDurationSeconds(
    provider.stream_inter_chunk_timeout_seconds ?? PROVIDER_DEFAULTS.stream_inter_chunk_timeout_seconds,
  ),
  stream_model_load_timeout_seconds: parseDurationSeconds(
    provider.stream_model_load_timeout_seconds ?? PROVIDER_DEFAULTS.stream_model_load_timeout_seconds,
  ),
  model_management_url: provider.model_management_url ?? "",
  is_active: provider.is_active ?? PROVIDER_DEFAULTS.is_active,
});

export function buildChangedFieldsCollector(provider: ProviderResponse) {
  const original: Record<string, unknown> = {
    name: provider.name,
    provider_type: provider.provider_type,
    base_url: provider.base_url,
    timeout_seconds: parseDurationSeconds(provider.timeout_seconds ?? PROVIDER_DEFAULTS.timeout_seconds),
    stream_first_token_timeout_seconds: parseDurationSeconds(
      provider.stream_first_token_timeout_seconds ?? PROVIDER_DEFAULTS.stream_first_token_timeout_seconds,
    ),
    stream_inter_chunk_timeout_seconds: parseDurationSeconds(
      provider.stream_inter_chunk_timeout_seconds ?? PROVIDER_DEFAULTS.stream_inter_chunk_timeout_seconds,
    ),
    stream_model_load_timeout_seconds: parseDurationSeconds(
      provider.stream_model_load_timeout_seconds ?? PROVIDER_DEFAULTS.stream_model_load_timeout_seconds,
    ),
    model_management_url: provider.model_management_url ?? "",
    is_active: provider.is_active ?? PROVIDER_DEFAULTS.is_active,
  };

  return (data: UpdateProviderFormData): UpdateProviderRequestWritable => {
    const changes: UpdateProviderRequestWritable = {};
    const entries = Object.entries(data).filter(
      ([key]) =>
        key !== "api_key" &&
        (key !== "stream_model_load_timeout_seconds" || data.provider_type === LLAMA_SWAP_PROVIDER_TYPE),
    );
    for (const [key, value] of entries) {
      if (value !== original[key]) {
        const effectiveValue = key === "model_management_url" && !value ? null : value;
        Object.assign(changes, { [key]: effectiveValue });
      }
    }
    if (data.api_key?.trim()) {
      changes.api_key = data.api_key;
    }
    return changes;
  };
}
