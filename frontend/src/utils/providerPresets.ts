import { PROVIDER_PRESETS, PROVIDER_TYPE, type ProviderType } from "@/types/api/contracts.gen";

type ProviderDisplayNameKey = (typeof PROVIDER_PRESETS)[number]["displayNameKey"];
export type ProviderOptionLabels = Record<ProviderDisplayNameKey, string>;

const providerPresetByType = new Map<ProviderType, (typeof PROVIDER_PRESETS)[number]>(
  PROVIDER_PRESETS.map((preset) => [preset.providerType, preset]),
);

export const DEFAULT_PROVIDER_TYPE = PROVIDER_TYPE.OPENAI_COMPATIBLE;
export const LLAMA_SWAP_PROVIDER_TYPE = PROVIDER_TYPE.LLAMA_SWAP;

export const getProviderPreset = (providerType: ProviderType) => providerPresetByType.get(providerType);

export const buildProviderOptions = (labels: ProviderOptionLabels) =>
  PROVIDER_PRESETS.map((preset) => ({
    value: preset.providerType,
    label: labels[preset.displayNameKey],
  }));
