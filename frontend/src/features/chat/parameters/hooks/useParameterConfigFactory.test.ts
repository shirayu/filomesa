import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { ChatParamKey, ChatParams, ParameterDefinition } from "@/types/chat";
import type { BooleanParameterConfig, NumberParameterConfig, TextareaParameterConfig } from "../inputs/ParameterInput";
import { useParameterConfigFactory } from "./useParameterConfigFactory";

const buildChatParams = (overrides: Partial<ChatParams> = {}): ChatParams => ({ ...overrides });

const createParameterDefinition = (overrides: Partial<ParameterDefinition>): ParameterDefinition => ({
  key: "temperature",
  type: "number",
  label: () => "label",
  description: () => "description",
  ...overrides,
});

const createUpdateChatParamMock = () =>
  vi.fn<(key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void>();

const createToggleVisibilityMock = () => vi.fn<(key: ChatParamKey) => void>();

describe("useParameterConfigFactory", () => {
  it("creates number parameter config and handlers", () => {
    const { result } = renderHook(() => useParameterConfigFactory());
    const updateChatParam = createUpdateChatParamMock();
    const toggleParamVisibility = createToggleVisibilityMock();

    const paramDef = createParameterDefinition({
      key: "temperature",
      type: "number",
      min: 0,
      max: 2,
      step: 0.1,
      defaultValue: 1,
      placeholder: () => "value between 0 and 2",
      label: () => "Temperature",
      description: () => "Controls randomness",
    });

    const config = result.current.createParameterConfig(
      paramDef,
      buildChatParams({ temperature: 0.6 }),
      { temperature: true },
      toggleParamVisibility,
      updateChatParam,
    );

    expect(config).not.toBeNull();
    if (config?.type !== "number") {
      throw new Error("expected number parameter config");
    }

    const numberConfig: NumberParameterConfig = config;
    expect(numberConfig.key).toBe("temperature");
    expect(numberConfig.descriptionKey).toBe("Controls randomness (Temperature)");
    expect(numberConfig.visible).toBe(true);
    expect(numberConfig.value).toBe(0.6);
    expect(numberConfig.min).toBe(0);
    expect(numberConfig.max).toBe(2);
    expect(numberConfig.step).toBe(0.1);
    expect(numberConfig.defaultValue).toBe(1);
    expect(numberConfig.placeholder).toBe("value between 0 and 2");

    numberConfig.onChange(0.9);
    expect(updateChatParam).toHaveBeenCalledWith("temperature", 0.9);

    numberConfig.onToggleVisibility();
    expect(toggleParamVisibility).toHaveBeenCalledWith("temperature");
  });

  it("resolves max_completion_tokens with fallback to max_tokens", () => {
    const { result } = renderHook(() => useParameterConfigFactory());
    const updateChatParam = createUpdateChatParamMock();
    const toggleParamVisibility = createToggleVisibilityMock();

    const paramDef = createParameterDefinition({
      key: "max_completion_tokens",
      type: "number",
      label: () => "maxCompletionTokens",
      description: () => "description",
    });

    const visibleParams = { maxCompletionTokens: true };

    const configWithExplicitValue = result.current.createParameterConfig(
      paramDef,
      buildChatParams({ max_completion_tokens: 800, max_tokens: 400 }),
      visibleParams,
      toggleParamVisibility,
      updateChatParam,
    );

    expect(configWithExplicitValue).not.toBeNull();
    expect(configWithExplicitValue?.value).toBe(800);
    expect(configWithExplicitValue?.visible).toBe(true);

    const configWithFallback = result.current.createParameterConfig(
      paramDef,
      buildChatParams({ max_tokens: 1234 }),
      visibleParams,
      toggleParamVisibility,
      updateChatParam,
    );

    expect(configWithFallback).not.toBeNull();
    expect(configWithFallback?.value).toBe(1234);

    const configWithNoValue = result.current.createParameterConfig(
      paramDef,
      buildChatParams({}),
      visibleParams,
      toggleParamVisibility,
      updateChatParam,
    );

    expect(configWithNoValue).not.toBeNull();
    expect(configWithNoValue?.value).toBeUndefined();
  });

  it("builds boolean parameter config with defaults", () => {
    const { result } = renderHook(() => useParameterConfigFactory());
    const updateChatParam = createUpdateChatParamMock();

    const paramDef = createParameterDefinition({
      key: "logprobs",
      type: "boolean",
      defaultValue: false,
      label: () => "logprobs",
      description: () => "desc",
    });

    const config = result.current.createParameterConfig(
      paramDef,
      buildChatParams({ logprobs: true }),
      { logprobs: false },
      vi.fn(),
      updateChatParam,
    );

    expect(config).not.toBeNull();
    if (config?.type !== "boolean") {
      throw new Error("expected boolean parameter config");
    }

    const booleanConfig: BooleanParameterConfig = config;
    expect(booleanConfig.value).toBe(true);
    expect(booleanConfig.defaultValue).toBe(false);
    expect(booleanConfig.visible).toBe(false);

    booleanConfig.onChange(false);
    expect(updateChatParam).toHaveBeenCalledWith("logprobs", false);
  });

  it("handles textarea JSON conversion and reset logic", () => {
    const { result } = renderHook(() => useParameterConfigFactory());
    const updateChatParam = createUpdateChatParamMock();

    const paramDef = createParameterDefinition({
      key: "logit_bias",
      type: "textarea",
      label: () => "logitBias",
      description: () => "desc",
      placeholder: () => "json",
    });

    const config = result.current.createParameterConfig(
      paramDef,
      buildChatParams({ logit_bias: { hello: 0.5 } satisfies Record<string, number> }),
      { logitBias: true },
      vi.fn(),
      updateChatParam,
    );

    expect(config).not.toBeNull();
    if (config?.type !== "textarea") {
      throw new Error("expected textarea parameter config");
    }

    const textareaConfig: TextareaParameterConfig = config;
    expect(textareaConfig.value).toBe('{\n  "hello": 0.5\n}');
    expect(textareaConfig.placeholder).toBe("json");

    textareaConfig.onChange("   ");
    expect(updateChatParam).toHaveBeenCalledWith("logit_bias", undefined);

    updateChatParam.mockClear();
    textareaConfig.onChange('{"token": 1}');
    expect(updateChatParam).toHaveBeenCalledWith("logit_bias", { token: 1 });

    updateChatParam.mockClear();
    textareaConfig.onChange("{invalid json");
    expect(updateChatParam).not.toHaveBeenCalled();
  });

  it("keeps raw textarea value when JSON parsing fails", () => {
    const { result } = renderHook(() => useParameterConfigFactory());
    const updateChatParam = createUpdateChatParamMock();

    const paramDef = createParameterDefinition({
      key: "logit_bias",
      type: "textarea",
      label: () => "logitBias",
      description: () => "desc",
    });

    const config = result.current.createParameterConfig(
      paramDef,
      buildChatParams(createInvalidPayload<Partial<ChatParams>>({ logit_bias: "not-json" })),
      { logitBias: true },
      vi.fn(),
      updateChatParam,
    );

    expect(config).not.toBeNull();
    if (config?.type !== "textarea") {
      throw new Error("expected textarea parameter config");
    }

    expect(config.value).toBe("not-json");

    config.onChange("{invalid");
    expect(updateChatParam).not.toHaveBeenCalled();
    expect(config.value).toBe("not-json");
  });

  it("skip config when dependsOn=logprobs and flag disabled", () => {
    const { result } = renderHook(() => useParameterConfigFactory());
    const paramDef = createParameterDefinition({
      key: "top_logprobs",
      type: "number",
      dependsOn: "logprobs",
      label: () => "topLogprobs",
      description: () => "desc",
    });

    const visibleParams = { topLogprobs: true };

    const hiddenConfig = result.current.createParameterConfig(
      paramDef,
      buildChatParams({ logprobs: false }),
      visibleParams,
      vi.fn(),
      vi.fn(),
    );

    expect(hiddenConfig).toBeNull();

    const visibleConfig = result.current.createParameterConfig(
      paramDef,
      buildChatParams({ logprobs: true, top_logprobs: 5 }),
      visibleParams,
      vi.fn(),
      vi.fn(),
    );

    expect(visibleConfig).not.toBeNull();
    expect(visibleConfig?.visible).toBe(true);
    expect(visibleConfig?.value).toBe(5);
  });
});
