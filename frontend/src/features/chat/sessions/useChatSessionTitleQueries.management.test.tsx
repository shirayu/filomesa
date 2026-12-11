import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_SETTING } from "@/hooks/userSettingState";
import { useUserSetting } from "@/hooks/useUserSetting";
import { buildModelAnnotationKey, buildModelMatchKey, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { BEFORE_STREAM_START_REQUEST_SOURCE_MODE } from "@/types/workflow/contracts.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { chatSessionService } from "./chatSessionService";
import { createTestMessage, createTestSession, createWrapper } from "./useChatSessionQueries.test-helpers";
import { useGenerateChatSessionTitle, useGenerateMultipleTitles } from "./useChatSessionTitleQueries";

const conversationModel = trustedWireModelId("conversation-model");
const titleModel = trustedWireModelId("title-model");
const { runWithModelLeaseMock, modelCatalog } = vi.hoisted(() => {
  const availableModels: ModelResponse[] = [];
  return {
    runWithModelLeaseMock: vi.fn((_model: unknown, operation: () => Promise<unknown>) => operation()),
    modelCatalog: { availableModels },
  };
});

const unmanagedModelResponse: ModelResponse = {
  id: titleModel,
  object: "model",
  created: 0,
  owned_by: "test",
  canonical_model_key: buildModelAnnotationKey(titleModel),
  model_match_key: buildModelMatchKey(titleModel),
  supports_model_management: false,
};

vi.mock("./chatSessionService", () => ({
  chatSessionService: {
    listSessions: vi.fn(),
    deleteSession: vi.fn(),
    updateTitle: vi.fn(),
    getChatHistory: vi.fn(),
  },
}));

vi.mock("../services/titleGenerationService", () => ({
  titleGenerationService: {
    generateTitle: vi.fn(),
    generateMultipleTitles: vi.fn(),
  },
}));

vi.mock("@/hooks/useUserSetting", () => ({ useUserSetting: vi.fn() }));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({ runWithModelLease: runWithModelLeaseMock }),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({ availableModels: modelCatalog.availableModels }),
}));

const setDedicatedTitleModel = () => {
  vi.mocked(useUserSetting).mockReturnValue({
    setting: {
      ...DEFAULT_SETTING,
      settings: {
        ...DEFAULT_SETTING.settings,
        chat: {
          ...DEFAULT_SETTING.settings.chat,
          title_generation: {
            ...DEFAULT_SETTING.settings.chat.title_generation,
            title_generation_model_enabled: true,
            title_generation_model_id: titleModel,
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

describe("title generation for providers without model management", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    modelCatalog.availableModels = [unmanagedModelResponse];
    setDedicatedTitleModel();
  });

  it("sends saved automatic title generation to inference without acquiring a model lease", async () => {
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValueOnce("Generated title");
    vi.mocked(chatSessionService.updateTitle).mockResolvedValueOnce({
      session: createTestSession({ id: buildSessionId("unmanaged-title"), title: "Generated title" }),
    });
    const messages = [createTestMessage({ text: "Hello" })];
    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({
      sessionId: buildSessionId("unmanaged-title"),
      conversationModel,
      model: conversationModel,
      messages,
      sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(titleGenerationService.generateTitle).toHaveBeenCalledWith(
      messages,
      expect.any(String),
      titleModel,
      expect.objectContaining({ sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO }),
    );
    expect(runWithModelLeaseMock).not.toHaveBeenCalled();
    expect(chatSessionService.updateTitle).toHaveBeenCalledWith(buildSessionId("unmanaged-title"), "Generated title");
  });

  it("sends manual title candidates to inference without acquiring a model lease", async () => {
    vi.mocked(titleGenerationService.generateMultipleTitles).mockResolvedValueOnce(["Candidate title"]);
    const messages = [createTestMessage({ text: "Hello" })];
    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel, model: conversationModel, messages });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(titleGenerationService.generateMultipleTitles).toHaveBeenCalledWith(
      messages,
      expect.any(String),
      titleModel,
      expect.any(Number),
      expect.objectContaining({ conversationModel }),
    );
    expect(runWithModelLeaseMock).not.toHaveBeenCalled();
  });

  it("keeps the lease for a title model that supports model management", async () => {
    modelCatalog.availableModels = [{ ...unmanagedModelResponse, supports_model_management: true }];
    vi.mocked(titleGenerationService.generateMultipleTitles).mockResolvedValueOnce(["Candidate title"]);
    const messages = [createTestMessage({ text: "Hello" })];
    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel, model: conversationModel, messages });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(runWithModelLeaseMock).toHaveBeenCalledWith(titleModel, expect.any(Function));
  });

  it("keeps the title generation lease until inference settles after the hook unmounts", async () => {
    modelCatalog.availableModels = [{ ...unmanagedModelResponse, supports_model_management: true }];
    let resolveInference!: (titles: string[]) => void;
    const inference = new Promise<string[]>((resolve) => {
      resolveInference = resolve;
    });
    let runnerSettled = false;
    runWithModelLeaseMock.mockImplementationOnce(async (_model, operation) => {
      try {
        return await operation();
      } finally {
        runnerSettled = true;
      }
    });
    vi.mocked(titleGenerationService.generateMultipleTitles).mockReturnValueOnce(inference);
    const messages = [createTestMessage({ text: "Hello" })];
    const { result, unmount } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel, model: conversationModel, messages });
    await waitFor(() => expect(titleGenerationService.generateMultipleTitles).toHaveBeenCalled());

    unmount();

    expect(runnerSettled).toBe(false);
    resolveInference(["Candidate title"]);
    await waitFor(() => expect(runnerSettled).toBe(true));
  });

  it("keeps the automatic title generation lease until inference settles after the hook unmounts", async () => {
    modelCatalog.availableModels = [{ ...unmanagedModelResponse, supports_model_management: true }];
    let resolveInference!: (title: string | null) => void;
    const inference = new Promise<string | null>((resolve) => {
      resolveInference = resolve;
    });
    let runnerSettled = false;
    runWithModelLeaseMock.mockImplementationOnce(async (_model, operation) => {
      try {
        return await operation();
      } finally {
        runnerSettled = true;
      }
    });
    vi.mocked(titleGenerationService.generateTitle).mockImplementationOnce((_messages, _prompt, model, options) => {
      const runWithModelLease = options.runWithModelLease;
      return model && runWithModelLease ? runWithModelLease(model, () => inference) : inference;
    });
    const sessionId = buildSessionId("unmounted-auto-title");
    const messages = [createTestMessage({ text: "Hello" })];
    const { result, unmount } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({
      sessionId,
      conversationModel,
      model: conversationModel,
      messages,
      sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
    });
    await waitFor(() => expect(titleGenerationService.generateTitle).toHaveBeenCalled());

    unmount();

    expect(runnerSettled).toBe(false);
    resolveInference("Generated title");
    await waitFor(() => expect(runnerSettled).toBe(true));
  });

  it("releases the automatic title generation lease at Stop without waiting for inference to settle", async () => {
    modelCatalog.availableModels = [{ ...unmanagedModelResponse, supports_model_management: true }];
    let runnerSettled = false;
    runWithModelLeaseMock.mockImplementationOnce(async (_model, operation) => {
      try {
        return await operation();
      } finally {
        runnerSettled = true;
      }
    });
    vi.mocked(titleGenerationService.generateTitle).mockImplementationOnce((_messages, _prompt, model, options) => {
      const runWithModelLease = options.runWithModelLease;
      const never = (signal?: AbortSignal) =>
        new Promise<string | null>((_, reject) => {
          signal?.addEventListener("abort", () => reject(signal.reason));
        });
      return model && runWithModelLease ? runWithModelLease(model, () => never(options.signal)) : never(options.signal);
    });
    const controller = new AbortController();
    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    const settled = expect(
      result.current.mutateAsync({
        sessionId: buildSessionId("stopped-auto-title"),
        conversationModel,
        model: conversationModel,
        messages: [createTestMessage({ text: "Hello" })],
        sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
        signal: controller.signal,
      }),
    ).rejects.toMatchObject({ name: "AbortError" });
    await waitFor(() => expect(titleGenerationService.generateTitle).toHaveBeenCalled());
    expect(runnerSettled).toBe(false);

    controller.abort();
    await settled;

    expect(runnerSettled).toBe(true);
  });

  it("does not start automatic title inference when lease acquisition fails", async () => {
    modelCatalog.availableModels = [{ ...unmanagedModelResponse, supports_model_management: true }];
    const leaseError = new Error("lease unavailable");
    runWithModelLeaseMock.mockRejectedValueOnce(leaseError);
    const messages = [createTestMessage({ text: "Hello" })];
    vi.mocked(chatSessionService.updateTitle).mockResolvedValueOnce({
      session: createTestSession({ id: buildSessionId("locked-title"), title: "Generated title" }),
    });
    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({
      sessionId: buildSessionId("locked-title"),
      conversationModel,
      model: conversationModel,
      messages,
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error).toMatchObject({ message: leaseError.message });
    expect(runWithModelLeaseMock).toHaveBeenCalledWith(titleModel, expect.any(Function));
    expect(titleGenerationService.generateTitle).not.toHaveBeenCalled();
  });

  it("does not start candidate inference when lease acquisition fails", async () => {
    modelCatalog.availableModels = [{ ...unmanagedModelResponse, supports_model_management: true }];
    const leaseError = new Error("lease unavailable");
    runWithModelLeaseMock.mockRejectedValueOnce(leaseError);
    const messages = [createTestMessage({ text: "Hello" })];
    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel, model: conversationModel, messages });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error).toMatchObject({ message: leaseError.message });
    expect(runWithModelLeaseMock).toHaveBeenCalledWith(titleModel, expect.any(Function));
    expect(titleGenerationService.generateMultipleTitles).not.toHaveBeenCalled();
  });

  it("propagates an inference error when an unmanaged title model rejects generation", async () => {
    const inferenceError = new Error("Inference failed");
    vi.mocked(titleGenerationService.generateMultipleTitles).mockRejectedValueOnce(inferenceError);
    const messages = [createTestMessage({ text: "Hello" })];
    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel, model: conversationModel, messages });

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(result.current.error).toBe(inferenceError);
    expect(runWithModelLeaseMock).not.toHaveBeenCalled();
  });
});
