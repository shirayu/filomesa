import { describe, expect, it } from "vitest";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { requireTitleGenerationModel, resolveTitleGenerationModel } from "./titleGenerationModel";

const chatModel = trustedWireModelId("chat-model");
const titleModel = trustedWireModelId("title-model");

describe("title generation model resolution", () => {
  it("uses the chat model while the dedicated model setting is disabled", () => {
    expect(
      resolveTitleGenerationModel(
        { title_generation_model_enabled: false, title_generation_model_id: titleModel },
        chatModel,
      ),
    ).toBe(chatModel);
  });

  it("uses the configured title model even when no chat model is selected", () => {
    expect(
      resolveTitleGenerationModel(
        { title_generation_model_enabled: true, title_generation_model_id: titleModel },
        null,
      ),
    ).toBe(titleModel);
  });

  it("fails closed when the enabled setting has no model ID", () => {
    expect(
      resolveTitleGenerationModel({ title_generation_model_enabled: true, title_generation_model_id: null }, chatModel),
    ).toBeNull();
    expect(() =>
      requireTitleGenerationModel({ title_generation_model_enabled: true, title_generation_model_id: null }, chatModel),
    ).toThrow("A dedicated title generation model is enabled but no model is configured");
  });
});
