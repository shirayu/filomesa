import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ModelResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { AUTO_TITLE_STOP_EXPECTATION as EXPECT } from "./titleGenerationStop.fixture";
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

const baseArgs: Parameters<typeof useAutoChatTitleGeneration>[0] = {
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

const abortError = () => new DOMException("The operation was aborted.", "AbortError");

/** A generator that stays pending until its signal aborts, like an in-flight HTTP request. */
const pendingUntilAborted = (signal: AbortSignal | undefined) =>
  new Promise<never>((_, reject) => {
    signal?.addEventListener("abort", () => reject(abortError()));
  });

describe("useAutoChatTitleGeneration Stop", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    modelCatalog.availableModels = [];
  });

  it("stops a saved automatic run silently and does not re-arm it", async () => {
    generateSavedTitleMock.mockImplementation(({ signal }: { signal?: AbortSignal }) => pendingUntilAborted(signal));
    const { result, rerender } = renderHook((args: typeof baseArgs) => useAutoChatTitleGeneration(args), {
      initialProps: baseArgs,
    });

    let running: Promise<void> = Promise.resolve();
    act(() => {
      running = result.current.triggerSavedSession(buildSessionId("session-1"));
    });
    await waitFor(() => expect(result.current.isGenerating).toBe(true));

    act(() => result.current.stop());
    expect(result.current.isGenerating).toBe(EXPECT.saved.progressVisibleAfterStop);
    await act(async () => running);

    expect(handleErrorMock.mock.calls.length > 0).toBe(EXPECT.saved.notified);
    rerender({
      ...baseArgs,
      messages: [...messages(), createTestMessage({ id: "msg-3", role: "user", text: "more" })],
    });
    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"));
    });
    expect(generateSavedTitleMock.mock.calls.length > 1).toBe(EXPECT.saved.rerunsAutomatically);
    expect(result.current.isGenerating).toBe(false);
  });

  it("runs automatic generation again after switching sessions", async () => {
    generateSavedTitleMock.mockImplementationOnce(({ signal }: { signal?: AbortSignal }) =>
      pendingUntilAborted(signal),
    );
    const { result, rerender } = renderHook((args: typeof baseArgs) => useAutoChatTitleGeneration(args), {
      initialProps: baseArgs,
    });
    let running: Promise<void> = Promise.resolve();
    act(() => {
      running = result.current.triggerSavedSession(buildSessionId("session-1"));
    });
    await waitFor(() => expect(result.current.isGenerating).toBe(true));
    act(() => result.current.stop());
    await act(async () => running);

    generateSavedTitleMock.mockResolvedValue("Next title");
    rerender({ ...baseArgs, sessionId: buildSessionId("session-2") });
    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-2"));
    });

    expect(generateSavedTitleMock.mock.calls.length === 2).toBe(EXPECT.afterSessionSwitch.automaticGenerationRunsAgain);
  });

  it("stops a temporary automatic run without changing the title or notifying, and does not retry", async () => {
    vi.mocked(titleGenerationService.generateTitle).mockImplementation(async (_m, _p, _model, options) =>
      pendingUntilAborted(options.signal),
    );
    const setTempTitle = vi.fn();
    const args = { ...baseArgs, isTempMode: true, sessionId: undefined, setTempTitle };
    const { result, rerender } = renderHook((props: typeof baseArgs) => useAutoChatTitleGeneration(props), {
      initialProps: args,
    });

    let running: Promise<void> = Promise.resolve();
    act(() => {
      running = result.current.triggerTempSession();
    });
    await waitFor(() => expect(result.current.isGenerating).toBe(true));
    act(() => result.current.stop());
    expect(result.current.isGenerating).toBe(EXPECT.temporary.progressVisibleAfterStop);
    await act(async () => running);

    expect(setTempTitle.mock.calls.length > 0).toBe(EXPECT.temporary.titleChanged);
    expect(handleErrorMock.mock.calls.length > 0).toBe(EXPECT.temporary.notified);
    rerender({ ...args });
    await act(async () => {
      await result.current.triggerTempSession();
    });
    expect(vi.mocked(titleGenerationService.generateTitle).mock.calls.length > 1).toBe(
      EXPECT.temporary.rerunsAutomatically,
    );
  });

  it("reports non-abort failures and clears progress", async () => {
    const error = new TypeError("Failed to fetch");
    generateSavedTitleMock.mockRejectedValueOnce(error);
    const { result } = renderHook(() => useAutoChatTitleGeneration(baseArgs));

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"));
    });

    expect(handleErrorMock).toHaveBeenCalledWith(error, "chat.sessions.titleGenerateError", undefined, "client-coded");
    expect(result.current.isGenerating).toBe(false);
  });

  it("clears progress on completion and tolerates Stop after completion or a double Stop", async () => {
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValue("Temp title");
    const setTempTitle = vi.fn();
    const { result } = renderHook(() =>
      useAutoChatTitleGeneration({ ...baseArgs, isTempMode: true, sessionId: undefined, setTempTitle }),
    );

    await act(async () => {
      await result.current.triggerTempSession();
    });
    expect(result.current.isGenerating).toBe(false);
    act(() => {
      result.current.stop();
      result.current.stop();
    });

    expect(setTempTitle).toHaveBeenCalledTimes(1);
    expect(setTempTitle).toHaveBeenCalledWith("Temp title");
    expect(handleErrorMock).not.toHaveBeenCalled();
  });

  it("discards a result that settles after Stop", async () => {
    let finish: (title: string) => void = () => {};
    vi.mocked(titleGenerationService.generateTitle).mockImplementation(
      () =>
        new Promise<string>((resolve) => {
          finish = resolve;
        }),
    );
    const setTempTitle = vi.fn();
    const { result } = renderHook(() =>
      useAutoChatTitleGeneration({ ...baseArgs, isTempMode: true, sessionId: undefined, setTempTitle }),
    );
    let running: Promise<void> = Promise.resolve();
    act(() => {
      running = result.current.triggerTempSession();
    });
    await waitFor(() => expect(result.current.isGenerating).toBe(true));
    act(() => result.current.stop());

    finish("Late title");
    await act(async () => running);

    expect(setTempTitle).not.toHaveBeenCalled();
    expect(handleErrorMock).not.toHaveBeenCalled();
  });
});
