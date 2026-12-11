import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CHAT_PARAM_CONSTRAINTS } from "@/types/api/contracts.gen";
import { CHAT_PARAM_FORM_HINTS } from "./chatParamFormHints";
import { getVisibilityKey, useParameterDefinitions } from "./parameterConfigs";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("useParameterDefinitions", () => {
  it("returns all expected parameter keys", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const keys = result.current.map((d) => d.key);
    expect(keys).toContain("temperature");
    expect(keys).toContain("max_completion_tokens");
    expect(keys).toContain("top_p");
    expect(keys).toContain("frequency_penalty");
    expect(keys).toContain("presence_penalty");
    expect(keys).toContain("n");
    expect(keys).toContain("seed");
    expect(keys).toContain("logit_bias");
    expect(keys).toContain("logprobs");
    expect(keys).toContain("top_logprobs");
  });

  it("temperature has correct type, range and default", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "temperature")!;
    expect(def.type).toBe("number");
    expect(def.min).toBe(CHAT_PARAM_CONSTRAINTS.temperature.min);
    expect(def.max).toBe(CHAT_PARAM_CONSTRAINTS.temperature.max);
    expect(def.defaultValue).toBe(CHAT_PARAM_FORM_HINTS.temperature.defaultValue);
  });

  it("max_completion_tokens has resetKeys including max_tokens", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "max_completion_tokens")!;
    expect(def.resetKeys).toContain("max_tokens");
  });

  it("seed has no defaultValue (optional field)", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "seed")!;
    expect(def.defaultValue).toBeUndefined();
    expect(def.placeholder).toBeDefined();
  });

  it("logit_bias is textarea type", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "logit_bias")!;
    expect(def.type).toBe("textarea");
  });

  it("logprobs is boolean type with resetKeys top_logprobs", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "logprobs")!;
    expect(def.type).toBe("boolean");
    expect(def.resetKeys).toContain("top_logprobs");
  });

  it("top_logprobs depends on logprobs", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "top_logprobs")!;
    expect(def.dependsOn).toBe("logprobs");
  });

  it("label and description are callable functions returning i18n keys", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "temperature")!;
    expect(typeof def.label).toBe("function");
    expect(def.label()).toBe("chat.parameters.temperature");
    expect(def.description!()).toBe("chat.parameters.temperatureDescription");
  });
});

describe("getVisibilityKey", () => {
  it("maps camelCase compound keys correctly", () => {
    expect(getVisibilityKey("max_completion_tokens")).toBe("maxCompletionTokens");
    expect(getVisibilityKey("top_p")).toBe("topP");
    expect(getVisibilityKey("frequency_penalty")).toBe("frequencyPenalty");
    expect(getVisibilityKey("presence_penalty")).toBe("presencePenalty");
    expect(getVisibilityKey("logit_bias")).toBe("logitBias");
    expect(getVisibilityKey("top_logprobs")).toBe("topLogprobs");
  });

  it("returns key as-is for simple keys (default case)", () => {
    expect(getVisibilityKey("temperature")).toBe("temperature");
    expect(getVisibilityKey("logprobs")).toBe("logprobs");
    expect(getVisibilityKey("n")).toBe("n");
    expect(getVisibilityKey("seed")).toBe("seed");
  });
});

describe("useParameterDefinitions – edge cases and defaults", () => {
  it("frequency_penalty has correct range and default", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "frequency_penalty")!;
    expect(def.type).toBe("number");
    expect(def.min).toBe(CHAT_PARAM_CONSTRAINTS.frequency_penalty.min);
    expect(def.max).toBe(CHAT_PARAM_CONSTRAINTS.frequency_penalty.max);
    expect(def.defaultValue).toBe(CHAT_PARAM_FORM_HINTS.frequency_penalty.defaultValue);
  });

  it("presence_penalty has correct range and default", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "presence_penalty")!;
    expect(def.min).toBe(CHAT_PARAM_CONSTRAINTS.presence_penalty.min);
    expect(def.max).toBe(CHAT_PARAM_CONSTRAINTS.presence_penalty.max);
    expect(def.defaultValue).toBe(CHAT_PARAM_FORM_HINTS.presence_penalty.defaultValue);
  });

  it("top_p has correct range and default", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "top_p")!;
    expect(def.min).toBe(CHAT_PARAM_CONSTRAINTS.top_p.min);
    expect(def.max).toBe(CHAT_PARAM_CONSTRAINTS.top_p.max);
    expect(def.defaultValue).toBe(CHAT_PARAM_FORM_HINTS.top_p.defaultValue);
  });

  it("n has correct range and default", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "n")!;
    expect(def.min).toBe(CHAT_PARAM_CONSTRAINTS.n.min);
    expect(def.max).toBe(CHAT_PARAM_FORM_HINTS.n.inputMax);
    expect(def.defaultValue).toBe(CHAT_PARAM_FORM_HINTS.n.defaultValue);
  });

  it("max_completion_tokens has correct range and default", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "max_completion_tokens")!;
    expect(def.min).toBe(CHAT_PARAM_CONSTRAINTS.max_completion_tokens.min);
    expect(def.max).toBe(CHAT_PARAM_FORM_HINTS.max_completion_tokens.inputMax);
    expect(def.defaultValue).toBe(CHAT_PARAM_FORM_HINTS.max_completion_tokens.defaultValue);
  });

  it("top_logprobs has correct range and default", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "top_logprobs")!;
    expect(def.min).toBe(CHAT_PARAM_CONSTRAINTS.top_logprobs.min);
    expect(def.max).toBe(CHAT_PARAM_CONSTRAINTS.top_logprobs.max);
    expect(def.defaultValue).toBe(CHAT_PARAM_FORM_HINTS.top_logprobs.defaultValue);
  });

  it("logprobs has false as defaultValue", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "logprobs")!;
    expect(def.defaultValue).toBe(CHAT_PARAM_FORM_HINTS.logprobs.defaultValue);
  });

  it("logit_bias has placeholder", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    const def = result.current.find((d) => d.key === "logit_bias")!;
    expect(def.placeholder).toBeDefined();
    expect(typeof def.placeholder).toBe("function");
  });

  it("all definitions have label and description as functions", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    for (const def of result.current) {
      expect(typeof def.label).toBe("function");
      if (def.description !== undefined) {
        expect(typeof def.description).toBe("function");
      }
    }
  });

  it("returns exactly 10 parameter definitions", () => {
    const { result } = renderHook(() => useParameterDefinitions());
    expect(result.current).toHaveLength(10);
  });
});
