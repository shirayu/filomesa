import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_SETTING } from "@/hooks/userSettingState";
import { useUserSetting } from "@/hooks/useUserSetting";
import { buildModelAnnotationKey, buildModelMatchKey, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { chatSessionService } from "./chatSessionService";
import { createTestMessage, createTestSession, createWrapper } from "./useChatSessionQueries.test-helpers";
import { useGenerateChatSessionTitle, useGenerateMultipleTitles } from "./useChatSessionTitleQueries";

const testModel = trustedWireModelId("gpt-4");
const dedicatedTitleModel = trustedWireModelId("title-only-model");
const { runWithModelLeaseMock, modelCatalog } = vi.hoisted(() => {
  const availableModels: ModelResponse[] = [];
  return {
    runWithModelLeaseMock: vi.fn((_model: unknown, operation: () => Promise<unknown>) => operation()),
    modelCatalog: { availableModels },
  };
});

vi.mock("./chatSessionService", () => ({
  chatSessionService: { listSessions: vi.fn(), deleteSession: vi.fn(), updateTitle: vi.fn(), getChatHistory: vi.fn() },
}));
vi.mock("../services/titleGenerationService", () => ({
  titleGenerationService: { generateTitle: vi.fn(), generateMultipleTitles: vi.fn() },
}));
vi.mock("@/hooks/useUserSetting", () => ({ useUserSetting: vi.fn() }));
vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({ runWithModelLease: runWithModelLeaseMock }),
}));
vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({ availableModels: modelCatalog.availableModels }),
}));

const setTitleSetting = (enabled: boolean, modelId: ReturnType<typeof trustedWireModelId> | null) => {
  vi.mocked(useUserSetting).mockReturnValue({
    setting: {
      ...DEFAULT_SETTING,
      settings: {
        ...DEFAULT_SETTING.settings,
        chat: {
          ...DEFAULT_SETTING.settings.chat,
          title_generation: {
            ...DEFAULT_SETTING.settings.chat.title_generation,
            auto_title_generation_prompt: "Generate a concise title",
            auto_multiple_title_generation_prompt: "Generate 3 title suggestions",
            auto_multiple_title_generation_max_tokens: 2000,
            title_generation_context_max_chars: 3000,
            title_generation_model_enabled: enabled,
            title_generation_model_id: modelId,
          },
        },
      },
    },
    syncSetting: () => {},
    reloadSetting: async () => {},
    enqueueChatModelViewPatch: () => {},
    isLoading: false,
  });
};

describe("title generation mutations Stop", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    modelCatalog.availableModels = [];
    setTitleSetting(false, null);
  });

  const messages = [createTestMessage({ id: "msg-1", role: "user", text: "Hello", parent_chat_message_id: null })];

  it("passes the caller signal to the service for the saved title, with and without workflow preflight", async () => {
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValue("Title");
    vi.mocked(chatSessionService.updateTitle).mockResolvedValue({
      session: createTestSession({ id: buildSessionId("session-1"), title: "Title" }),
    });
    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });
    const signal = new AbortController().signal;
    const base = { sessionId: buildSessionId("session-1"), conversationModel: testModel, model: testModel, messages };

    await result.current.mutateAsync({ ...base, signal });
    await result.current.mutateAsync({ ...base, signal, sourceMode: "auto" });

    for (const call of vi.mocked(titleGenerationService.generateTitle).mock.calls) {
      expect(call[3].signal).toBe(signal);
    }
    expect(titleGenerationService.generateTitle).toHaveBeenCalledTimes(2);
  });

  it("does not update the saved title when Stop lands after the model produced one", async () => {
    const controller = new AbortController();
    vi.mocked(titleGenerationService.generateTitle).mockImplementation(async () => {
      controller.abort();
      return "Late title";
    });
    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    await expect(
      result.current.mutateAsync({
        sessionId: buildSessionId("session-1"),
        conversationModel: testModel,
        model: testModel,
        messages,
        signal: controller.signal,
      }),
    ).rejects.toMatchObject({ name: "AbortError" });

    expect(chatSessionService.updateTitle).not.toHaveBeenCalled();
  });

  it("does nothing when the signal is already aborted before the saved title starts", async () => {
    const controller = new AbortController();
    controller.abort();
    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    await expect(
      result.current.mutateAsync({
        sessionId: buildSessionId("session-1"),
        conversationModel: testModel,
        model: testModel,
        signal: controller.signal,
      }),
    ).rejects.toMatchObject({ name: "AbortError" });

    expect(chatSessionService.getChatHistory).not.toHaveBeenCalled();
    expect(titleGenerationService.generateTitle).not.toHaveBeenCalled();
    expect(chatSessionService.updateTitle).not.toHaveBeenCalled();
  });

  it("passes the caller signal to candidate generation", async () => {
    vi.mocked(titleGenerationService.generateMultipleTitles).mockResolvedValue(["A"]);
    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });
    const signal = new AbortController().signal;

    await result.current.mutateAsync({ conversationModel: testModel, model: testModel, messages, signal });

    expect(vi.mocked(titleGenerationService.generateMultipleTitles).mock.calls[0]?.[4].signal).toBe(signal);
  });

  it("releases the candidate lease when Stop lands before the operation starts", async () => {
    setTitleSetting(true, dedicatedTitleModel);
    modelCatalog.availableModels = [
      {
        id: dedicatedTitleModel,
        object: "model",
        created: 0,
        owned_by: "test",
        canonical_model_key: buildModelAnnotationKey(dedicatedTitleModel),
        model_match_key: buildModelMatchKey(dedicatedTitleModel),
        supports_model_management: true,
      },
    ];
    const controller = new AbortController();
    let released = 0;
    runWithModelLeaseMock.mockImplementationOnce(async (_model: unknown, operation: () => Promise<unknown>) => {
      controller.abort();
      try {
        return await operation();
      } finally {
        released += 1;
      }
    });
    vi.mocked(titleGenerationService.generateMultipleTitles).mockImplementation(async (_m, _p, _model, _t, options) => {
      options.signal?.throwIfAborted();
      return ["never"];
    });
    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    await expect(
      result.current.mutateAsync({
        conversationModel: testModel,
        model: testModel,
        messages,
        signal: controller.signal,
      }),
    ).rejects.toMatchObject({ name: "AbortError" });

    expect(released).toBe(1);
  });
});
