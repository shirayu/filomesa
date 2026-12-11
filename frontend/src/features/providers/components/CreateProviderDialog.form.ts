import { z } from "zod";
import type { ProviderType } from "@/types/api/contracts.gen";
import { PROVIDER_REQUEST_CONSTRAINTS } from "@/types/api/contracts.gen";
import { zProviderType } from "@/types/api/zod.gen";

const isLowercaseIdChar = (char: string): boolean =>
  (char >= "a" && char <= "z") || (char >= "0" && char <= "9") || char === "_" || char === "-";
const isLowercaseId = (value: string): boolean => [...value].every(isLowercaseIdChar);

export const createProviderSchema = (chunkTimeoutError: string, providerTypeRequiredError: string) =>
  z
    .object({
      id: z
        .string()
        .min(1, "Provider ID is required")
        .max(64, "Provider ID must be less than 64 characters")
        .refine(isLowercaseId, "Provider ID must contain only lowercase letters, numbers, hyphens, and underscores"),
      name: z
        .string()
        .min(PROVIDER_REQUEST_CONSTRAINTS.name.minLength, "Display name is required")
        .max(PROVIDER_REQUEST_CONSTRAINTS.name.maxLength),
      provider_type: zProviderType.nullable().refine((value): value is ProviderType => value !== null, {
        message: providerTypeRequiredError,
      }),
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

export type CreateProviderFormInput = z.input<ReturnType<typeof createProviderSchema>>;
export type CreateProviderFormData = z.output<ReturnType<typeof createProviderSchema>>;
