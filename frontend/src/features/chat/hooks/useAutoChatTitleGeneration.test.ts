import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildModelAnnotationKey, buildModelMatchKey, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ModelResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { BEFORE_STREAM_START_REQUEST_SOURCE_MODE } from "@/types/workflow/contracts.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { useAutoChatTitleGeneration } from "./useAutoChatTitleGeneration";

const { generateSavedTitleMock, updateSavedTitleMock, handleErrorMock, runWithModelLeaseMock } = vi.hoisted(() => ({
  generateSavedTitleMock: vi.fn(),
  updateSavedTitleMock: vi.fn(),
  handleErrorMock: vi.fn(),
  runWithModelLeaseMock: vi.fn((_model: unknown, operation: () => Promise<unknown>) => operation()),
}));
const modelCatalog = vi.hoisted(() => {
  const availableModels: ModelResponse[] = [];
  return { availableModels };
});
const testModel = trustedWireModelId("model-1");

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: handleErrorMock }),
}));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({ runWithModelLease: runWithModelLeaseMock }),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({ availableModels: modelCatalog.availableModels }),
}));

vi.mock("../sessions/useChatSessionTitleQueries", () => ({
  useGenerateChatSessionTitle: () => ({
    mutateAsync: generateSavedTitleMock,
    isPending: false,
  }),
}));
vi.mock("../sessions/useChatSessionQueries", () => ({
  useUpdateChatSessionTitle: () => ({ mutateAsync: updateSavedTitleMock }),
}));

vi.mock("../services/titleGenerationService", () => ({
  titleGenerationService: {
    generateTitle: vi.fn(),
  },
}));

const messages = (): Message[] => [
  createTestMessage({ id: "msg-1", role: "user", text: "hello" }),
  createTestMessage({ id: "msg-2", role: "assistant", text: "hi" }),
];

const defaultArgs: Parameters<typeof useAutoChatTitleGeneration>[0] = {
  messages: messages(),
  isLoading: false,
  setting: {
    auto_title_generation_enabled: true,
    title_generation_media_enabled: false,
    auto_title_generation_prompt: "Generate a title",
    title_generation_model_enabled: false,
    title_generation_model_id: null,
  },
  selectedModel: testModel,
  automationWorkflows: [],
  isTempMode: false,
  tempTitle: null,
  setTempTitle: vi.fn(),
  sessionId: buildSessionId("session-1"),
};

describe("useAutoChatTitleGeneration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    modelCatalog.availableModels = [];
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValue("Temp title");
    generateSavedTitleMock.mockResolvedValue("Saved title");
  });

  it("generates a temporary title without requesting a lease for an unmanaged model", async () => {
    modelCatalog.availableModels = [
      {
        id: testModel,
        object: "model",
        created: 0,
        owned_by: "test",
        canonical_model_key: buildModelAnnotationKey(testModel),
        model_match_key: buildModelMatchKey(testModel),
        supports_model_management: false,
      },
    ];
    const args = {
      ...defaultArgs,
      isTempMode: true,
      sessionId: undefined,
      setTempTitle: vi.fn(),
    };
    const { result } = renderHook(() => useAutoChatTitleGeneration(args));

    await act(async () => {
      await result.current.triggerTempSession();
    });

    expect(titleGenerationService.generateTitle).toHaveBeenCalledWith(
      args.messages,
      "Generate a title",
      testModel,
      expect.not.objectContaining({ runWithModelLease: expect.any(Function) }),
    );
    expect(runWithModelLeaseMock).not.toHaveBeenCalled();
  });

  it("does not generate an automatic temporary title when lease acquisition fails", async () => {
    const leaseError = new Error("lease unavailable");
    runWithModelLeaseMock.mockRejectedValueOnce(leaseError);
    vi.mocked(titleGenerationService.generateTitle).mockImplementationOnce(
      async (_messages, _prompt, model, options) => {
        const runWithModelLease = options.runWithModelLease;
        if (!model || !runWithModelLease) return null;
        return runWithModelLease(model, async () => "Generated title");
      },
    );
    const setTempTitle = vi.fn();
    const { result } = renderHook(() => useAutoChatTitleGeneration({ ...defaultArgs, isTempMode: true, setTempTitle }));

    await act(async () => result.current.triggerTempSession());

    expect(runWithModelLeaseMock).toHaveBeenCalledWith(testModel, expect.any(Function));
    expect(titleGenerationService.generateTitle).toHaveBeenCalledOnce();
    expect(setTempTitle).not.toHaveBeenCalled();
    expect(handleErrorMock).toHaveBeenCalledWith(
      leaseError,
      "chat.sessions.titleGenerateError",
      undefined,
      "client-coded",
    );
  });

  it("does not generate saved titles when guard conditions are not met", async () => {
    const guardCases = [
      { targetSessionId: null },
      { setting: { ...defaultArgs.setting, auto_title_generation_enabled: false } },
      { selectedModel: null },
      { isLoading: true },
      { messages: [messages()[0]] },
      { messages: [messages()[0], { ...messages()[1], isStreaming: true }] },
    ];

    for (const guardCase of guardCases) {
      const { result, unmount } = renderHook(() => useAutoChatTitleGeneration({ ...defaultArgs, ...guardCase }));

      await act(async () => {
        await result.current.triggerSavedSession(
          "targetSessionId" in guardCase ? guardCase.targetSessionId : buildSessionId("session-1"),
        );
      });
      unmount();
    }

    expect(generateSavedTitleMock).not.toHaveBeenCalled();
  });

  it("generates a saved title once per session and resets when the session changes", async () => {
    const { result, rerender } = renderHook((args: typeof defaultArgs) => useAutoChatTitleGeneration(args), {
      initialProps: defaultArgs,
    });

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"));
      await result.current.triggerSavedSession(buildSessionId("session-1"));
    });

    expect(generateSavedTitleMock).toHaveBeenCalledTimes(1);
    expect(generateSavedTitleMock).toHaveBeenCalledWith({
      sessionId: buildSessionId("session-1"),
      model: testModel,
      conversationModel: testModel,
      messages: defaultArgs.messages,
      automationWorkflows: [],
      sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
      signal: expect.any(AbortSignal),
    });

    rerender({ ...defaultArgs, sessionId: buildSessionId("session-2") });

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-2"));
    });

    expect(generateSavedTitleMock).toHaveBeenCalledTimes(2);
  });

  it("uses the dedicated title model when the chat model is unselected", async () => {
    const dedicatedModel = trustedWireModelId("dedicated-title-model");
    const sessionId = buildSessionId("session-dedicated-title-model");
    const initialProps: Parameters<typeof useAutoChatTitleGeneration>[0] = { ...defaultArgs, selectedModel: null };
    const { result, rerender } = renderHook(
      (args: Parameters<typeof useAutoChatTitleGeneration>[0]) =>
        useAutoChatTitleGeneration({
          ...args,
          setting: {
            ...defaultArgs.setting,
            title_generation_model_enabled: true,
            title_generation_model_id: dedicatedModel,
            title_generation_context_max_chars: 1500,
          },
          sessionId,
        }),
      { initialProps },
    );

    await result.current.triggerSavedSession(sessionId);
    expect(generateSavedTitleMock).not.toHaveBeenCalled();

    rerender({ ...defaultArgs, selectedModel: testModel });
    await waitFor(() => expect(generateSavedTitleMock).toHaveBeenCalledTimes(1));

    expect(generateSavedTitleMock).toHaveBeenCalledWith(expect.objectContaining({ sessionId, model: dedicatedModel }));
  });

  it("does not automatically retry saved title generation after a failure", async () => {
    const error = new Error("generate failed");
    generateSavedTitleMock.mockRejectedValueOnce(error).mockResolvedValueOnce("Saved title");
    const { result, rerender } = renderHook(() => useAutoChatTitleGeneration(defaultArgs));

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"));
    });
    rerender();
    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"));
    });

    expect(handleErrorMock).toHaveBeenCalledWith(error, "chat.sessions.titleGenerateError", undefined, "client-coded");
    expect(generateSavedTitleMock).toHaveBeenCalledTimes(1);
  });

  it("retries a saved title once after an initial loading skip using the saved messages", async () => {
    const { result, rerender } = renderHook((args: typeof defaultArgs) => useAutoChatTitleGeneration(args), {
      initialProps: { ...defaultArgs, isLoading: true },
    });

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"), defaultArgs.messages);
    });
    expect(generateSavedTitleMock).not.toHaveBeenCalled();

    rerender({ ...defaultArgs, isLoading: false });
    await act(async () => {
      await Promise.resolve();
    });

    expect(generateSavedTitleMock).toHaveBeenCalledTimes(1);
    expect(generateSavedTitleMock).toHaveBeenCalledWith({
      sessionId: buildSessionId("session-1"),
      model: testModel,
      conversationModel: testModel,
      messages: defaultArgs.messages,
      automationWorkflows: [],
      sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
      signal: expect.any(AbortSignal),
    });

    rerender({ ...defaultArgs, isLoading: false });
    expect(generateSavedTitleMock).toHaveBeenCalledTimes(1);
  });

  it("discards a pending saved title intent when the session changes or a title appears", async () => {
    const { result, rerender } = renderHook((args: typeof defaultArgs) => useAutoChatTitleGeneration(args), {
      initialProps: { ...defaultArgs, isLoading: true },
    });

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"), defaultArgs.messages);
    });
    rerender({ ...defaultArgs, isLoading: false, sessionId: buildSessionId("session-2") });
    rerender({ ...defaultArgs, isLoading: false, sessionTitle: "Existing title" });

    expect(generateSavedTitleMock).not.toHaveBeenCalled();
  });

  it("does not automatically retry an API failure from a consumed pending intent", async () => {
    const error = new Error("generate failed");
    generateSavedTitleMock.mockRejectedValueOnce(error);
    const { result, rerender } = renderHook((args: typeof defaultArgs) => useAutoChatTitleGeneration(args), {
      initialProps: { ...defaultArgs, isLoading: true },
    });

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"), defaultArgs.messages);
    });
    rerender({ ...defaultArgs, isLoading: false });
    await act(async () => {
      await Promise.resolve();
    });
    rerender({ ...defaultArgs, isLoading: false });

    expect(generateSavedTitleMock).toHaveBeenCalledTimes(1);
  });

  it("reports a reason-specific message for a recognized client coded saved-session failure", async () => {
    const error = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED);
    generateSavedTitleMock.mockRejectedValueOnce(error);
    const { result } = renderHook(() => useAutoChatTitleGeneration(defaultArgs));

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"));
    });

    expect(handleErrorMock).toHaveBeenCalledWith(error, "chat.sessions.titleGenerateError", undefined, "client-coded");
  });

  it("does not generate temp titles when guard conditions are not met", async () => {
    const guardCases = [
      { isTempMode: false },
      { tempTitle: "Existing title", isTempMode: true },
      { isLoading: true, isTempMode: true },
      { setting: { ...defaultArgs.setting, auto_title_generation_enabled: false }, isTempMode: true },
      { selectedModel: null, isTempMode: true },
      { messages: [messages()[0]], isTempMode: true },
      { messages: [messages()[0], { ...messages()[1], isStreaming: true }], isTempMode: true },
    ];

    for (const guardCase of guardCases) {
      const { result, unmount } = renderHook(() => useAutoChatTitleGeneration({ ...defaultArgs, ...guardCase }));

      await act(async () => {
        await result.current.triggerTempSession();
      });
      unmount();
    }

    expect(titleGenerationService.generateTitle).not.toHaveBeenCalled();
  });

  it("generates a temp title with AUTO source mode and does not retry the same message count after success", async () => {
    const setTempTitle = vi.fn();
    const { result } = renderHook(() => useAutoChatTitleGeneration({ ...defaultArgs, isTempMode: true, setTempTitle }));

    await act(async () => {
      await result.current.triggerTempSession();
      await result.current.triggerTempSession();
    });

    expect(titleGenerationService.generateTitle).toHaveBeenCalledTimes(1);
    expect(titleGenerationService.generateTitle).toHaveBeenCalledWith(
      defaultArgs.messages,
      "Generate a title",
      testModel,
      {
        automationWorkflows: [],
        conversationModel: testModel,
        sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
        contextMaxChars: 3000,
        runWithModelLease: runWithModelLeaseMock,
        signal: expect.any(AbortSignal),
      },
    );
    expect(setTempTitle).toHaveBeenCalledWith("Temp title");
  });

  it("uses the dedicated model for temporary-session automatic titles", async () => {
    const dedicatedModel = trustedWireModelId("temporary-title-only-model");
    const initialProps: Parameters<typeof useAutoChatTitleGeneration>[0] = { ...defaultArgs, selectedModel: null };
    const { result, rerender } = renderHook(
      (args: Parameters<typeof useAutoChatTitleGeneration>[0]) =>
        useAutoChatTitleGeneration({
          ...args,
          setting: {
            ...defaultArgs.setting,
            title_generation_model_enabled: true,
            title_generation_model_id: dedicatedModel,
            title_generation_context_max_chars: 1500,
          },
          isTempMode: true,
          setTempTitle: vi.fn(),
        }),
      { initialProps },
    );

    await act(async () => result.current.triggerTempSession());
    expect(titleGenerationService.generateTitle).not.toHaveBeenCalled();

    rerender({ ...defaultArgs, selectedModel: testModel });
    await act(async () => result.current.triggerTempSession());

    expect(titleGenerationService.generateTitle).toHaveBeenCalledWith(
      messages(),
      "Generate a title",
      dedicatedModel,
      expect.objectContaining({ sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO, contextMaxChars: 1500 }),
    );
    expect(titleGenerationService.generateTitle).toHaveBeenCalledWith(
      expect.anything(),
      expect.any(String),
      dedicatedModel,
      expect.objectContaining({ runWithModelLease: runWithModelLeaseMock }),
    );
  });

  it("restores temp generating state but does not automatically retry after a failure", async () => {
    const error = new Error("temp failed");
    vi.mocked(titleGenerationService.generateTitle).mockRejectedValueOnce(error);
    const setTempTitle = vi.fn();
    const { result, rerender } = renderHook((args: typeof defaultArgs) => useAutoChatTitleGeneration(args), {
      initialProps: { ...defaultArgs, isTempMode: true, setTempTitle },
    });

    await act(async () => {
      await result.current.triggerTempSession();
    });

    expect(result.current.isGenerating).toBe(false);
    expect(handleErrorMock).toHaveBeenCalledWith(error, "chat.sessions.titleGenerateError", undefined, "client-coded");

    rerender({ ...defaultArgs, isTempMode: true, setTempTitle });
    await act(async () => {
      await result.current.triggerTempSession();
    });

    expect(titleGenerationService.generateTitle).toHaveBeenCalledTimes(1);
    expect(setTempTitle).not.toHaveBeenCalled();
  });

  it("reports a reason-specific message for a recognized client coded temp-session failure", async () => {
    const error = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT);
    vi.mocked(titleGenerationService.generateTitle).mockRejectedValueOnce(error);
    const setTempTitle = vi.fn();
    const { result } = renderHook(() => useAutoChatTitleGeneration({ ...defaultArgs, isTempMode: true, setTempTitle }));

    await act(async () => {
      await result.current.triggerTempSession();
    });

    expect(handleErrorMock).toHaveBeenCalledWith(error, "chat.sessions.titleGenerateError", undefined, "client-coded");
  });
});
