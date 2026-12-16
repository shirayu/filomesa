import { AudioLines, Brain, Image, ListChecks, type LucideIcon, Network } from "lucide-react";
import type { ModelCapabilities, ModelResponse } from "@/types/api/types.gen";

export type ModelCapabilityKey = Exclude<keyof ModelCapabilities, "reasoning_efforts">;
export type ModelCapabilityDirection = "in" | "out" | "none";
export type ModelCapabilityFilterKey = ModelCapabilityKey | "reasoning_enabled";

export interface ModelCapabilityPresentation {
  modality: "image" | "audio" | "reasoning" | "decision" | "embeddings";
  direction: ModelCapabilityDirection;
  icon: LucideIcon;
  labelKey: string;
}

export const MODEL_CAPABILITY_PRESENTATION: Record<ModelCapabilityKey, ModelCapabilityPresentation> = {
  image_input: {
    modality: "image",
    direction: "in",
    icon: Image,
    labelKey: "chat.models.capability.image_input",
  },
  image_output: {
    modality: "image",
    direction: "out",
    icon: Image,
    labelKey: "chat.models.capability.image_output",
  },
  audio_input: {
    modality: "audio",
    direction: "in",
    icon: AudioLines,
    labelKey: "chat.models.capability.audio_input",
  },
  audio_output: {
    modality: "audio",
    direction: "out",
    icon: AudioLines,
    labelKey: "chat.models.capability.audio_output",
  },
  reasoning: {
    modality: "reasoning",
    direction: "none",
    icon: Brain,
    labelKey: "models.details.reasoning",
  },
  decision_output: {
    modality: "decision",
    direction: "out",
    icon: ListChecks,
    labelKey: "chat.models.capability.decision_output",
  },
  embeddings: {
    modality: "embeddings",
    direction: "none",
    icon: Network,
    labelKey: "chat.models.capability.embeddings",
  },
};

export const MODEL_CAPABILITY_KEYS = Object.keys(MODEL_CAPABILITY_PRESENTATION) as ModelCapabilityKey[];

const getModelCapabilityLabel = (capability: ModelCapabilityKey, t: (key: string) => string): string =>
  t(MODEL_CAPABILITY_PRESENTATION[capability].labelKey);

export const getModelCapabilityFilterLabel = (
  capability: ModelCapabilityFilterKey,
  t: (key: string) => string,
): string =>
  capability === "reasoning_enabled" ? t("chat.models.reasoningEnabled") : getModelCapabilityLabel(capability, t);

export const getSupportedModelCapabilityKeys = (model: ModelResponse): ModelCapabilityKey[] =>
  MODEL_CAPABILITY_KEYS.filter((capability) => model.capabilities?.[capability] === "supported");

// Decision models emit typed decisions instead of chat text, so only an explicit `supported`
// excludes a model from chat; `unknown` metadata stays chat-eligible.
export const isDecisionOnlyModel = (model: ModelResponse): boolean =>
  model.capabilities?.decision_output === "supported";

// Embedding models do not produce chat completions, so only an explicit `supported` excludes a
// model from chat candidates; `unknown` and `unsupported` stay chat-eligible. The model library
// and details keep listing them with their purpose.
export const isEmbeddingsModel = (model: ModelResponse): boolean => model.capabilities?.embeddings === "supported";
