import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { buildModelAnnotationKey, buildModelMatchKey, buildWireModelId } from "@/test/utils/semantic-type-builders";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { ModelResponse } from "@/types/api/types.gen";
import { useReasoningEffortChatParams } from "./useReasoningEffortChatParams";

const settingFixture = { ...USER_SETTING_DEFAULTS, reasoning_effort_default: null };

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({ setting: settingFixture }),
}));

const buildModel = (overrides: Partial<ModelResponse> = {}): ModelResponse => ({
  id: buildWireModelId("model-a"),
  object: "model",
  created: 0,
  owned_by: "fixture",
  canonical_model_key: buildModelAnnotationKey("model-a"),
  model_match_key: buildModelMatchKey("model-a"),
  capabilities: { reasoning: "supported" },
  ...overrides,
});

describe("useReasoningEffortChatParams", () => {
  it("merges the composer generation-parameter base into chatParams", () => {
    const model = buildModel({ recommended_chat_params: { temperature: 0.4 } });
    const { result } = renderHook(() => useReasoningEffortChatParams([model], model.id, CHAT_BOUNDARY_KEYS.new));

    expect(result.current.chatParams.temperature).toBe(0.4);
  });

  it("layers the reasoning effort override on top of the generation-parameter base", () => {
    const model = buildModel({ recommended_chat_params: { temperature: 0.4 } });
    const { result } = renderHook(() => useReasoningEffortChatParams([model], model.id, CHAT_BOUNDARY_KEYS.new));

    act(() => result.current.reasoningEffortSelection.setOverride("high"));

    expect(result.current.chatParams.temperature).toBe(0.4);
    expect(result.current.chatParams.reasoning_effort).toBe("high");
  });

  it("maps the session-scoped history range into the pre-workflow prompt config", () => {
    const { result } = renderHook(() => useReasoningEffortChatParams([], null, CHAT_BOUNDARY_KEYS.new));

    act(() => result.current.generationParameters.setHistoryMessageCount(4));
    expect(result.current.workingPromptConfig?.history_message_count).toBe(4);

    act(() => result.current.generationParameters.setHistoryMessageCount(0));
    expect(result.current.workingPromptConfig?.history_message_count).toBe(0);

    act(() => result.current.generationParameters.setHistoryMessageCount(null));
    expect(result.current.workingPromptConfig).toBeNull();
  });
});

describe("useReasoningEffortChatParams structured output", () => {
  it("adds no response_format by default", () => {
    const { result } = renderHook(() => useReasoningEffortChatParams([], null, CHAT_BOUNDARY_KEYS.new));
    expect("response_format" in result.current.chatParams).toBe(false);
  });

  it("composes json_object and json_schema into chatParams", () => {
    const { result } = renderHook(() => useReasoningEffortChatParams([], null, CHAT_BOUNDARY_KEYS.new));

    act(() => result.current.structuredOutput.setMode("json_object"));
    expect(result.current.chatParams.response_format).toEqual({ type: "json_object" });

    act(() => result.current.structuredOutput.setMode("json_schema"));
    act(() => result.current.structuredOutput.setSchemaText('{"type":"object"}'));
    expect(result.current.chatParams.response_format).toEqual({
      type: "json_schema",
      json_schema: { name: "response", schema: { type: "object" } },
    });
  });

  it("omits response_format while the schema is invalid instead of degrading silently", () => {
    const { result } = renderHook(() => useReasoningEffortChatParams([], null, CHAT_BOUNDARY_KEYS.new));
    act(() => result.current.structuredOutput.setMode("json_schema"));
    act(() => result.current.structuredOutput.setSchemaText("{oops"));

    expect(result.current.structuredOutput.resolution.status).toBe("invalid");
    expect(result.current.structuredOutput.isActive).toBe(true);
    expect("response_format" in result.current.chatParams).toBe(false);
  });

  it("keeps the selection across model switches and resets on a chat boundary change", () => {
    const modelA = buildModel();
    const modelB = buildModel({ id: buildWireModelId("model-b") });
    const { result, rerender } = renderHook(
      ({ model, key }) => useReasoningEffortChatParams([modelA, modelB], model, key),
      { initialProps: { model: modelA.id as string, key: CHAT_BOUNDARY_KEYS.new } },
    );
    act(() => result.current.structuredOutput.setMode("json_object"));

    rerender({ model: modelB.id, key: CHAT_BOUNDARY_KEYS.new });
    expect(result.current.chatParams.response_format).toEqual({ type: "json_object" });

    rerender({ model: modelB.id, key: CHAT_BOUNDARY_KEYS.temp });
    expect(result.current.structuredOutput.draft.mode).toBe("default");
    expect("response_format" in result.current.chatParams).toBe(false);
  });
});
