import { describe, expect, it } from "vitest";
import { trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";
import { DEFAULT_MODEL_SELECTOR_SETTINGS, fromApiSettings, toApiSettings } from "./modelMeta";

describe("model selector settings", () => {
  it("uses generated defaults for the remaining settings", () => {
    expect(DEFAULT_MODEL_SELECTOR_SETTINGS).toEqual({
      contextWindowOverrides: [],
    });
  });

  it("round-trips the public settings contract", () => {
    const settings = {
      contextWindowOverrides: [
        { model_id: trustedWireModelId("local/model"), context_window_tokens: trustedTokenCount(32_000) },
      ],
    };

    expect(fromApiSettings(toApiSettings(settings))).toEqual(settings);
  });
});
