import { describe, expect, it } from "vitest";
import { trustedDurationSeconds, trustedProviderId } from "@/types/semantic-types.gen";
import { buildProviderDraftModelTestRequest, type ProviderDraftFormValues } from "./providerDraftModelTest";

const llamaSwapDraft: ProviderDraftFormValues = {
  provider_type: "llama_swap",
  base_url: "https://llama.example/v1",
  api_key: "draft-secret",
  timeout_seconds: trustedDurationSeconds(45),
  model_management_url: "https://llama.example/admin",
  stream_model_load_timeout_seconds: trustedDurationSeconds(180),
};

describe("buildProviderDraftModelTestRequest", () => {
  it("maps every Create field to the generated draft-test request", () => {
    expect(buildProviderDraftModelTestRequest(llamaSwapDraft)).toEqual({
      provider_type: "llama_swap",
      base_url: "https://llama.example/v1",
      api_key: "draft-secret",
      timeout_seconds: trustedDurationSeconds(45),
      model_management_url: "https://llama.example/admin",
      stream_model_load_timeout_seconds: trustedDurationSeconds(180),
    });
  });

  it("adds only the saved provider ID for an Edit request", () => {
    expect(buildProviderDraftModelTestRequest(llamaSwapDraft, trustedProviderId("llama"))).toEqual({
      provider_type: "llama_swap",
      base_url: "https://llama.example/v1",
      api_key: "draft-secret",
      timeout_seconds: trustedDurationSeconds(45),
      model_management_url: "https://llama.example/admin",
      stream_model_load_timeout_seconds: trustedDurationSeconds(180),
      provider_id: trustedProviderId("llama"),
    });
  });

  it("omits blank optional fields and provider-only timeout for other provider types", () => {
    expect(
      buildProviderDraftModelTestRequest({
        ...llamaSwapDraft,
        provider_type: "openai_compatible",
        api_key: "   ",
        model_management_url: "  ",
      }),
    ).toEqual({
      provider_type: "openai_compatible",
      base_url: "https://llama.example/v1",
      timeout_seconds: trustedDurationSeconds(45),
    });
  });
});
