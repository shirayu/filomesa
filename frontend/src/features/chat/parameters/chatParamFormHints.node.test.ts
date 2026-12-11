import { describe, expect, it } from "vitest";
import { CHAT_PARAM_FORM_HINTS } from "./chatParamFormHints";

// Pins the UI form decisions so parameter editor wiring tests can assert
// against the shared constants without becoming self-validating loops.
describe("CHAT_PARAM_FORM_HINTS", () => {
  it("pins numeric defaults and steps shared by both parameter editors", () => {
    expect(CHAT_PARAM_FORM_HINTS.temperature).toEqual({ step: 0.1, defaultValue: 1.0 });
    expect(CHAT_PARAM_FORM_HINTS.top_p).toEqual({ step: 0.1, defaultValue: 1.0 });
    expect(CHAT_PARAM_FORM_HINTS.frequency_penalty).toEqual({ step: 0.1, defaultValue: 0.0 });
    expect(CHAT_PARAM_FORM_HINTS.presence_penalty).toEqual({ step: 0.1, defaultValue: 0.0 });
    expect(CHAT_PARAM_FORM_HINTS.top_logprobs).toEqual({ step: 1, defaultValue: 5 });
    expect(CHAT_PARAM_FORM_HINTS.logprobs).toEqual({ defaultValue: false });
  });

  it("pins practical input caps that are UI hints, not backend API constraints", () => {
    expect(CHAT_PARAM_FORM_HINTS.max_completion_tokens).toEqual({ step: 1, defaultValue: 1000, inputMax: 8192 });
    expect(CHAT_PARAM_FORM_HINTS.n).toEqual({ step: 1, defaultValue: 1, inputMax: 5 });
  });
});
