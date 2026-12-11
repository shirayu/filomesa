import { CHAT_PARAM_CONSTRAINTS } from "@/types/api/contracts.gen";
import type { ChatParameterKey, RecommendedChatParams } from "@/types/api/types.gen";
import { zChatParameterKey, zRecommendedChatParams } from "@/types/api/zod.gen";
import { CHAT_PARAM_FORM_HINTS } from "../chatParamFormHints";

/**
 * MVP composer-exposed generation parameters. The generated ChatParameterKey runtime value is
 * the source of truth shared by model metadata, recommendations, preferences, and composer
 * consumers.
 */
export const COMPOSER_PARAMETER_KEYS = zChatParameterKey.options;

export type ComposerParameterOrigin = "recommended" | "custom";

export type ComposerParameterValue = {
  key: ChatParameterKey;
  origin: ComposerParameterOrigin;
  /** Effective numeric value, undefined when the model has no recommendation. */
  value: number | undefined;
  recommendedValue: number | undefined;
};

export const getRecommendedValue = (
  recommended: RecommendedChatParams | null | undefined,
  key: ChatParameterKey,
): number | undefined => recommended?.[key] ?? undefined;

/**
 * Validates a custom value against the generated recommendation contract. This keeps the
 * composer state boundary aligned with the backend's range and integer constraints instead of
 * relying on HTML input validity.
 */
export const isValidComposerParameterValue = (key: ChatParameterKey, value: number): boolean =>
  zRecommendedChatParams.safeParse({ [key]: value }).success;

export const parseComposerParameterInput = (key: ChatParameterKey, raw: string): number | undefined => {
  if (raw.trim() === "") return undefined;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && isValidComposerParameterValue(key, parsed) ? parsed : undefined;
};

/** Numeric input step per composer-exposed parameter, shared by the popover and pinned row. */
export const COMPOSER_PARAMETER_STEP: Record<ChatParameterKey, number | undefined> = {
  temperature: CHAT_PARAM_FORM_HINTS.temperature.step,
  top_p: CHAT_PARAM_FORM_HINTS.top_p.step,
  frequency_penalty: CHAT_PARAM_FORM_HINTS.frequency_penalty.step,
  presence_penalty: CHAT_PARAM_FORM_HINTS.presence_penalty.step,
  max_completion_tokens: CHAT_PARAM_FORM_HINTS.max_completion_tokens.step,
  seed: undefined,
};

/** Numeric input min/max per composer-exposed parameter, shared by the popover and pinned row. */
export const getComposerParameterConstraint = (key: ChatParameterKey): { min?: number; max?: number } | undefined => {
  switch (key) {
    case "temperature":
      return CHAT_PARAM_CONSTRAINTS.temperature;
    case "top_p":
      return CHAT_PARAM_CONSTRAINTS.top_p;
    case "frequency_penalty":
      return CHAT_PARAM_CONSTRAINTS.frequency_penalty;
    case "presence_penalty":
      return CHAT_PARAM_CONSTRAINTS.presence_penalty;
    case "max_completion_tokens":
      return CHAT_PARAM_CONSTRAINTS.max_completion_tokens;
    case "seed":
      return undefined;
  }
};
