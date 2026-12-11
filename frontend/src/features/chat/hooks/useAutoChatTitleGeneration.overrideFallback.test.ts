import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { useAutoChatTitleGeneration } from "./useAutoChatTitleGeneration";

const { generateSavedTitleMock, handleErrorMock } = vi.hoisted(() => ({
  generateSavedTitleMock: vi.fn(),
  handleErrorMock: vi.fn(),
}));
const testModel = trustedWireModelId("model-1");
const overrideWorkflow: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("title-override-fallback-workflow"),
  name: "title override fallback workflow",
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
  events: [
    {
      id: "title-override-event",
      trigger: "trigger.chat.before_stream_start",
      when: true,
      steps: [
        { type: "step.control.stop_workflow", params: {} },
        { type: "step.set.title_override", params: { title_format: "Title {date}" } },
      ],
    },
  ],
};
const makeMessages = (): Message[] => [
  createTestMessage({ id: "override-msg-1", role: "user", text: "hello" }),
  createTestMessage({ id: "override-msg-2", role: "assistant", text: "hi" }),
];
const baseArgs: Parameters<typeof useAutoChatTitleGeneration>[0] = {
  messages: makeMessages(),
  isLoading: false,
  setting: {
    auto_title_generation_enabled: true,
    title_generation_media_enabled: false,
    auto_title_generation_prompt: "Generate a title",
    title_generation_model_enabled: false,
    title_generation_model_id: null,
  },
  selectedModel: null,
  automationWorkflows: [overrideWorkflow],
  isTempMode: false,
  tempTitle: null,
  setTempTitle: vi.fn(),
  sessionId: buildSessionId("override-fallback-session"),
};

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: handleErrorMock }),
}));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({ runWithModelLease: (_model: unknown, operation: () => Promise<unknown>) => operation() }),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({ availableModels: [] }),
}));

vi.mock("../sessions/useChatSessionTitleQueries", () => ({
  useGenerateChatSessionTitle: () => ({ mutateAsync: generateSavedTitleMock, isPending: false }),
  useUpdateChatSessionTitle: () => ({ mutateAsync: vi.fn(), isPending: false }),
}));

vi.mock("../services/titleGenerationService", () => ({
  titleGenerationService: { generateTitle: vi.fn() },
}));

describe("automatic title override fallback", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    generateSavedTitleMock.mockResolvedValue("Saved title");
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValue(null);
  });

  it("reports a missing dedicated model when preflight selects no override", async () => {
    generateSavedTitleMock.mockResolvedValueOnce(undefined);
    const { result } = renderHook(() =>
      useAutoChatTitleGeneration({
        ...baseArgs,
        selectedModel: testModel,
        setting: { ...baseArgs.setting, title_generation_model_enabled: true },
      }),
    );

    await act(async () => result.current.triggerSavedSession(baseArgs.sessionId));

    expect(handleErrorMock).toHaveBeenCalledWith(
      expect.objectContaining({ message: "A dedicated title generation model is enabled but no model is configured" }),
      "chat.sessions.titleGenerateError",
    );
  });

  it("waits for a conversation model before deciding whether title generation can continue", async () => {
    generateSavedTitleMock.mockResolvedValue("Saved title");
    const { result, rerender } = renderHook(
      (args: Parameters<typeof useAutoChatTitleGeneration>[0]) => useAutoChatTitleGeneration(args),
      { initialProps: baseArgs },
    );

    await act(async () => result.current.triggerSavedSession(baseArgs.sessionId));
    expect(generateSavedTitleMock).not.toHaveBeenCalled();

    await act(async () => {
      rerender({ ...baseArgs, selectedModel: testModel });
      await Promise.resolve();
    });

    expect(generateSavedTitleMock).toHaveBeenCalledTimes(1);
  });

  it("reports a missing dedicated model for a temporary title when preflight yields no override", async () => {
    const { result } = renderHook(() =>
      useAutoChatTitleGeneration({
        ...baseArgs,
        selectedModel: testModel,
        setting: { ...baseArgs.setting, title_generation_model_enabled: true },
        isTempMode: true,
      }),
    );

    await act(async () => result.current.triggerTempSession());

    expect(handleErrorMock).toHaveBeenCalledWith(
      expect.objectContaining({ message: "A dedicated title generation model is enabled but no model is configured" }),
      "chat.sessions.titleGenerateError",
      undefined,
      "client-coded",
    );
  });
});
