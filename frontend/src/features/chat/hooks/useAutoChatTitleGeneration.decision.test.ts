import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { useAutoChatTitleGeneration } from "./useAutoChatTitleGeneration";

const { generateSavedTitleMock, updateSavedTitleMock, handleErrorMock, runWithModelLeaseMock } = vi.hoisted(() => ({
  generateSavedTitleMock: vi.fn(),
  updateSavedTitleMock: vi.fn(),
  handleErrorMock: vi.fn(),
  runWithModelLeaseMock: vi.fn((_model: unknown, operation: () => Promise<unknown>) => operation()),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({ useApiErrorHandler: () => ({ handleError: handleErrorMock }) }));
vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({ runWithModelLease: runWithModelLeaseMock }),
}));
vi.mock("@/hooks/resources/useModels", () => ({ useModels: () => ({ availableModels: [] }) }));
vi.mock("../sessions/useChatSessionTitleQueries", () => ({
  useGenerateChatSessionTitle: () => ({ mutateAsync: generateSavedTitleMock, isPending: false }),
}));
vi.mock("../sessions/useChatSessionQueries", () => ({
  useUpdateChatSessionTitle: () => ({ mutateAsync: updateSavedTitleMock }),
}));
vi.mock("../services/titleGenerationService", () => ({ titleGenerationService: { generateTitle: vi.fn() } }));

const decisionMessages = (): Message[] => [
  {
    id: buildMessageId("decision-input"),
    role: "user",
    parts: [
      {
        type: "decision_input",
        model: trustedWireModelId("llama/decider"),
        state: "  The ticket is open.  ",
        questions: { q1: { type: "noul", instructions: "Is it urgent?" } },
      },
    ],
    session_id: null,
    user_id: null,
    parent_chat_message_id: null,
    created_at: "2026-02-20T00:00:00Z",
  },
  createTestMessage({ id: "decision-output", role: "assistant", text: "" }),
];

const baseArgs: Parameters<typeof useAutoChatTitleGeneration>[0] = {
  messages: decisionMessages(),
  isLoading: false,
  setting: {
    auto_title_generation_enabled: true,
    title_generation_media_enabled: false,
    auto_title_generation_prompt: "Generate a title",
    title_generation_model_enabled: false,
    title_generation_model_id: null,
  },
  selectedModel: null,
  automationWorkflows: [],
  isTempMode: false,
  tempTitle: null,
  setTempTitle: vi.fn(),
  sessionId: buildSessionId("session-1"),
};

// Each variant must give the same deterministic title: chat auto-title off, dedicated model enabled but unset.
const settingVariants = [
  { name: "chat auto-title enabled", setting: baseArgs.setting },
  { name: "chat auto-title disabled", setting: { ...baseArgs.setting, auto_title_generation_enabled: false } },
  {
    name: "dedicated title model enabled but unset",
    setting: { ...baseArgs.setting, title_generation_model_enabled: true, title_generation_model_id: null },
  },
];

describe("Decision automatic titles", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    updateSavedTitleMock.mockResolvedValue(undefined);
  });

  it.each(settingVariants)("saves the literal title without inference or lease: $name", async ({ setting }) => {
    const { result } = renderHook(() => useAutoChatTitleGeneration({ ...baseArgs, setting }));

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"));
      await result.current.triggerSavedSession(buildSessionId("session-1"));
    });

    expect(updateSavedTitleMock).toHaveBeenCalledTimes(1);
    expect(updateSavedTitleMock).toHaveBeenCalledWith({
      sessionId: buildSessionId("session-1"),
      title: "The ticket is open.",
    });
    expect(generateSavedTitleMock).not.toHaveBeenCalled();
    expect(titleGenerationService.generateTitle).not.toHaveBeenCalled();
    expect(runWithModelLeaseMock).not.toHaveBeenCalled();
    expect(handleErrorMock).not.toHaveBeenCalled();
  });

  it.each(settingVariants)(
    "sets the literal temporary title without inference or lease: $name",
    async ({ setting }) => {
      const setTempTitle = vi.fn();
      const { result } = renderHook(() =>
        useAutoChatTitleGeneration({ ...baseArgs, setting, isTempMode: true, setTempTitle }),
      );

      await act(async () => {
        await result.current.triggerTempSession();
      });

      expect(setTempTitle).toHaveBeenCalledExactlyOnceWith("The ticket is open.");
      expect(titleGenerationService.generateTitle).not.toHaveBeenCalled();
      expect(runWithModelLeaseMock).not.toHaveBeenCalled();
      expect(handleErrorMock).not.toHaveBeenCalled();
    },
  );

  describe("without an explicit trigger call (the Decision save path never calls one)", () => {
    const persisted = (sessionId: string | null): Message[] =>
      decisionMessages().map((message) => ({ ...message, session_id: sessionId ? buildSessionId(sessionId) : null }));

    it.each(settingVariants)("titles a persisted saved Decision session on its own: $name", async ({ setting }) => {
      renderHook(() => useAutoChatTitleGeneration({ ...baseArgs, setting, messages: persisted("session-1") }));

      await waitFor(() => expect(updateSavedTitleMock).toHaveBeenCalledTimes(1));
      expect(updateSavedTitleMock).toHaveBeenCalledWith({
        sessionId: buildSessionId("session-1"),
        title: "The ticket is open.",
      });
      expect(generateSavedTitleMock).not.toHaveBeenCalled();
      expect(runWithModelLeaseMock).not.toHaveBeenCalled();
    });

    it("waits until the Decision messages are persisted in the open session", async () => {
      const { rerender } = renderHook(
        ({ messages }: { messages: Message[] }) => useAutoChatTitleGeneration({ ...baseArgs, messages }),
        { initialProps: { messages: persisted(null) } },
      );
      await act(async () => {});
      expect(updateSavedTitleMock).not.toHaveBeenCalled();

      rerender({ messages: persisted("session-1") });
      await waitFor(() => expect(updateSavedTitleMock).toHaveBeenCalledTimes(1));
    });

    it("never titles a session from messages that belong to another session", async () => {
      renderHook(() => useAutoChatTitleGeneration({ ...baseArgs, messages: persisted("session-0") }));
      await act(async () => {});
      expect(updateSavedTitleMock).not.toHaveBeenCalled();
    });

    it("keeps an existing saved title", async () => {
      renderHook(() =>
        useAutoChatTitleGeneration({ ...baseArgs, messages: persisted("session-1"), sessionTitle: "Manual title" }),
      );
      await act(async () => {});
      expect(updateSavedTitleMock).not.toHaveBeenCalled();
    });

    it.each(settingVariants)("titles a temporary Decision chat on its own: $name", async ({ setting }) => {
      const setTempTitle = vi.fn();
      renderHook(() => useAutoChatTitleGeneration({ ...baseArgs, setting, isTempMode: true, setTempTitle }));

      await waitFor(() => expect(setTempTitle).toHaveBeenCalledExactlyOnceWith("The ticket is open."));
      expect(runWithModelLeaseMock).not.toHaveBeenCalled();
    });
  });

  it("does not automatically retry a failed saved Decision title update", async () => {
    const error = new Error("title update failed");
    updateSavedTitleMock.mockRejectedValueOnce(error);
    const messages = baseArgs.messages.map((message) => ({ ...message, session_id: buildSessionId("session-1") }));
    const { rerender } = renderHook((args: typeof baseArgs) => useAutoChatTitleGeneration(args), {
      initialProps: { ...baseArgs, messages },
    });

    await waitFor(() =>
      expect(handleErrorMock).toHaveBeenCalledWith(
        error,
        "chat.sessions.titleGenerateError",
        undefined,
        "client-coded",
      ),
    );
    rerender({ ...baseArgs, messages: [...messages] });
    await act(async () => {});

    expect(updateSavedTitleMock).toHaveBeenCalledTimes(1);
  });

  it("keeps an existing saved or temporary title", async () => {
    const setTempTitle = vi.fn();
    const saved = renderHook(() => useAutoChatTitleGeneration({ ...baseArgs, sessionTitle: "Manual title" }));
    const temp = renderHook(() =>
      useAutoChatTitleGeneration({ ...baseArgs, isTempMode: true, tempTitle: "Manual title", setTempTitle }),
    );

    await act(async () => {
      await saved.result.current.triggerSavedSession(buildSessionId("session-1"));
      await temp.result.current.triggerTempSession();
    });

    expect(updateSavedTitleMock).not.toHaveBeenCalled();
    expect(setTempTitle).not.toHaveBeenCalled();
  });

  it("applies a deferred title to the original session once loading finishes", async () => {
    const messages = decisionMessages().map((message) => ({ ...message, session_id: buildSessionId("session-1") }));
    const { rerender } = renderHook((args: typeof baseArgs) => useAutoChatTitleGeneration(args), {
      initialProps: { ...baseArgs, messages, isLoading: true },
    });
    await act(async () => {});
    expect(updateSavedTitleMock).not.toHaveBeenCalled();

    rerender({ ...baseArgs, messages, isLoading: false });
    await act(async () => {});

    expect(updateSavedTitleMock).toHaveBeenCalledExactlyOnceWith({
      sessionId: buildSessionId("session-1"),
      title: "The ticket is open.",
    });
  });

  it("does not move a deferred title to the session navigated to", async () => {
    const { result, rerender } = renderHook((args: typeof baseArgs) => useAutoChatTitleGeneration(args), {
      initialProps: { ...baseArgs, isLoading: true },
    });

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"));
    });
    rerender({ ...baseArgs, isLoading: false, sessionId: buildSessionId("session-2"), messages: [] });
    await act(async () => {});

    expect(updateSavedTitleMock).not.toHaveBeenCalled();
  });

  it("leaves ordinary chat to the model path", async () => {
    const { result } = renderHook(() =>
      useAutoChatTitleGeneration({
        ...baseArgs,
        selectedModel: trustedWireModelId("model-1"),
        messages: [
          createTestMessage({ id: "m1", role: "user", text: "hello" }),
          createTestMessage({ id: "m2", role: "assistant", text: "hi" }),
        ],
      }),
    );

    await act(async () => {
      await result.current.triggerSavedSession(buildSessionId("session-1"));
    });

    expect(updateSavedTitleMock).not.toHaveBeenCalled();
    expect(generateSavedTitleMock).toHaveBeenCalledTimes(1);
  });
});
