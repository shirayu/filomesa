import { PROVIDER_TYPE } from "@/types/api/contracts.gen";
import type { ModelCapabilities, ModelResponse } from "@/types/api/types.gen";

/**
 * Capabilities used for title generation requests.
 *
 * llama-swap does not report reasoning support and llama.cpp accepts `reasoning_effort: "none"` on any model,
 * so an undeclared model is treated as supported to let title requests switch thinking off without per-model setup.
 * An explicit `unsupported` declaration is kept.
 */
export const resolveTitleModelCapabilities = (model: ModelResponse | undefined): ModelCapabilities | undefined => {
  const capabilities = model?.capabilities;
  if (model?.provider_type !== PROVIDER_TYPE.LLAMA_SWAP || capabilities?.reasoning === "unsupported") {
    return capabilities;
  }
  // lint: domain-spread-allow - same-context capability projection preserves the other directions
  return { ...capabilities, reasoning: "supported" };
};
