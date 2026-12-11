import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  buildModelAnnotationKey,
  buildModelMatchKey,
  buildSessionId,
  buildWireModelId,
} from "@/test/utils/semantic-type-builders";
import type { ModelResponse } from "@/types/api/types.gen";
import { zChatParameterKey } from "@/types/api/zod.gen";
import { COMPOSER_PARAMETER_KEYS } from "./generationParameterTypes";
import { useChatGenerationParameters } from "./useChatGenerationParameters";

const buildModel = (overrides: Partial<ModelResponse> = {}): ModelResponse => ({
  id: buildWireModelId("model-a"),
  object: "model",
  created: 0,
  owned_by: "fixture",
  canonical_model_key: buildModelAnnotationKey("model-a"),
  model_match_key: buildModelMatchKey("model-a"),
  ...overrides,
});

describe("useChatGenerationParameters", () => {
  it("uses the generated ChatParameterKey runtime vocabulary directly", () => {
    expect(COMPOSER_PARAMETER_KEYS).toBe(zChatParameterKey.options);
  });

  it("defaults every MVP key to the model recommendation (inherit-recommended)", () => {
    const model = buildModel({ recommended_chat_params: { temperature: 0.4, seed: 7 } });
    const { result } = renderHook(() => useChatGenerationParameters([model], model.id, CHAT_BOUNDARY_KEYS.new));

    const temperature = result.current.parameters.find((p) => p.key === "temperature");
    expect(temperature).toMatchObject({ origin: "recommended", value: 0.4, recommendedValue: 0.4 });
    expect(result.current.effectiveBase.temperature).toBe(0.4);
    expect(result.current.effectiveBase.seed).toBe(7);
    expect(result.current.effectiveBase.top_p).toBeUndefined();
  });

  it("keeps a custom override across model switches without copying the new recommendation", () => {
    const modelA = buildModel({ recommended_chat_params: { temperature: 0.4 } });
    const modelB = buildModel({
      id: buildWireModelId("model-b"),
      canonical_model_key: buildModelAnnotationKey("model-b"),
      model_match_key: buildModelMatchKey("model-b"),
      recommended_chat_params: { temperature: 0.9 },
    });
    const { result, rerender } = renderHook(
      ({ selectedModel }: { selectedModel: string }) =>
        useChatGenerationParameters([modelA, modelB], selectedModel, CHAT_BOUNDARY_KEYS.new),
      { initialProps: { selectedModel: modelA.id } },
    );

    act(() => result.current.setCustomValue("temperature", 0.1));
    rerender({ selectedModel: modelB.id });

    const temperature = result.current.parameters.find((p) => p.key === "temperature");
    expect(temperature).toMatchObject({ origin: "custom", value: 0.1, recommendedValue: 0.9 });
  });

  it("clears overrides when the session scope key changes but not on a plain model switch", () => {
    const modelA = buildModel();
    const sessionA = createSessionChatBoundaryKey(buildSessionId("session-a"));
    const sessionB = createSessionChatBoundaryKey(buildSessionId("session-b"));
    const { result, rerender } = renderHook(
      ({ scopeKey }: { scopeKey: typeof sessionA }) => useChatGenerationParameters([modelA], modelA.id, scopeKey),
      { initialProps: { scopeKey: sessionA } },
    );

    act(() => result.current.setCustomValue("temperature", 0.3));
    expect(result.current.hasActiveOverride("temperature")).toBe(true);

    rerender({ scopeKey: sessionA });
    expect(result.current.hasActiveOverride("temperature")).toBe(true);

    rerender({ scopeKey: sessionB });
    expect(result.current.hasActiveOverride("temperature")).toBe(false);
    expect(result.current.historyMessageCount).toBeNull();
  });

  it("keeps the numeric history setting in the session scope", () => {
    const sessionA = createSessionChatBoundaryKey(buildSessionId("session-a"));
    const sessionB = createSessionChatBoundaryKey(buildSessionId("session-b"));
    const { result, rerender } = renderHook(
      ({ scopeKey }: { scopeKey: typeof sessionA }) => useChatGenerationParameters([], null, scopeKey),
      { initialProps: { scopeKey: sessionA } },
    );

    act(() => result.current.setHistoryMessageCount(4));
    expect(result.current.historyMessageCount).toBe(4);

    act(() => result.current.setHistoryMessageCount(0));
    expect(result.current.historyMessageCount).toBe(0);

    rerender({ scopeKey: sessionB });
    expect(result.current.historyMessageCount).toBeNull();
  });

  it("resetToRecommended clears a single key back to inherit-recommended", () => {
    const model = buildModel({ recommended_chat_params: { temperature: 0.4 } });
    const { result } = renderHook(() => useChatGenerationParameters([model], model.id, CHAT_BOUNDARY_KEYS.new));

    act(() => result.current.setCustomValue("temperature", 0.9));
    act(() => result.current.resetToRecommended("temperature"));

    const temperature = result.current.parameters.find((p) => p.key === "temperature");
    expect(temperature).toMatchObject({ origin: "recommended", value: 0.4 });
    expect(result.current.hasActiveOverride("temperature")).toBe(false);
  });

  it.each([
    ["temperature", 3],
    ["top_p", -0.1],
    ["frequency_penalty", 2.1],
    ["max_completion_tokens", 0],
    ["seed", 1.5],
  ] as const)("rejects an invalid custom value for %s", (key, value) => {
    const model = buildModel();
    const { result } = renderHook(() => useChatGenerationParameters([model], model.id, CHAT_BOUNDARY_KEYS.new));

    act(() => result.current.setCustomValue(key, value));

    expect(result.current.hasActiveOverride(key)).toBe(false);
    expect(result.current.effectiveBase[key]).toBeUndefined();
  });
});
