import { PROVIDER_TYPE } from "@/types/api/contracts.gen";
import type { ModelCapabilities, ModelResponse } from "@/types/api/types.gen";

/**
 * Capabilities used for title generation requests.
 *
 * Title generation uses `none` to switch reasoning off. llama.cpp accepts that
 * special value on every model, while llama-swap keeps its existing title-only
 * fallback for undeclared reasoning. Explicit llama-swap unsupported remains authoritative.
 */
export const resolveTitleModelCapabilities = (model: ModelResponse | undefined): ModelCapabilities | undefined => {
  const capabilities = model?.capabilities;
  if (model?.provider_type === PROVIDER_TYPE.LLAMA_CPP) {
    return withTitleReasoning(capabilities);
  }
  if (model?.provider_type !== PROVIDER_TYPE.LLAMA_SWAP || capabilities?.reasoning === "unsupported") {
    return capabilities;
  }
  return withTitleReasoning(capabilities);
};

const withTitleReasoning = (capabilities: ModelCapabilities | undefined): ModelCapabilities => {
  const declaredEfforts = capabilities?.reasoning_efforts;
  // lint: domain-spread-allow - same-context capability projection preserves the other directions
  return {
    ...capabilities,
    reasoning: "supported",
    ...(declaredEfforts == null
      ? {}
      : { reasoning_efforts: declaredEfforts.includes("none") ? declaredEfforts : [...declaredEfforts, "none"] }),
  };
};
