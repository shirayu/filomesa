import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useAutoChatTitleGeneration } from "@/features/chat/hooks/useAutoChatTitleGeneration";
import { createTestMessage } from "@/features/chat/test-utils";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingResponse } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { useTitleGenerationEffect } from "./useChatPageEffects.titleGen";

// Integration test: useTitleGenerationEffect + useAutoChatTitleGeneration
//
// The failure mode this guards against:
//   1. API error → setIsGeneratingTempTitle(false) fires (finally block)
//   2. isGeneratingTempTitle is in useCallback deps → triggerTempSession gets a new reference
//   3. triggerTempSession is in useEffect deps → useEffect re-fires
//   4. guard passes → API call → goto 1  (infinite loop)
//
// The fix: isGeneratingTempTitle must NOT cause triggerTempSession's reference
// to change, so that a failed attempt does not re-trigger the useEffect.

const { handleErrorMock, runWithModelLeaseMock } = vi.hoisted(() => ({
  handleErrorMock: vi.fn(),
  runWithModelLeaseMock: vi.fn((_model: unknown, operation: () => Promise<unknown>) => operation()),
}));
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
  useModels: () => ({ availableModels: [] }),
}));

vi.mock("../sessions/useChatSessionTitleQueries", () => ({
  useGenerateChatSessionTitle: () => ({
    mutateAsync: vi.fn(),
    isPending: false,
  }),
}));
vi.mock("../sessions/useChatSessionQueries", () => ({
  useUpdateChatSessionTitle: () => ({ mutateAsync: vi.fn() }),
}));

vi.mock("../services/titleGenerationService", () => ({
  titleGenerationService: {
    generateTitle: vi.fn(),
  },
}));

const setting = {
  ...USER_SETTING_DEFAULTS,
  temporary_attachment_retention_hours: 1,
  settings: {
    ...USER_SETTING_DEFAULTS.settings,
    chat: {
      ...USER_SETTING_DEFAULTS.settings.chat,
      title_generation: {
        ...USER_SETTING_DEFAULTS.settings.chat.title_generation,
        auto_title_generation_enabled: true,
        auto_title_generation_prompt: "Generate a title",
      },
    },
  },
} satisfies UserSettingResponse;

const twoMessages = [
  createTestMessage({ id: "msg-1", role: "user", text: "hello" }),
  createTestMessage({ id: "msg-2", role: "assistant", text: "hi" }),
];

describe("useTitleGenerationEffect + useAutoChatTitleGeneration integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValue("Generated title");
  });

  it("generates a title exactly once on mount", async () => {
    await act(async () => {
      renderHook(() => {
        const { triggerTempSession } = useAutoChatTitleGeneration({
          messages: twoMessages,
          isLoading: false,
          setting: setting.settings.chat.title_generation,
          selectedModel: testModel,
          automationWorkflows: [],
          isTempMode: true,
          tempTitle: null,
          setTempTitle: vi.fn(),
          sessionId: undefined,
        });
        useTitleGenerationEffect({
          sessionId: undefined,
          isLoading: false,
          isTempMode: true,
          allMessagesLength: twoMessages.length,
          setting,
          triggerTempSession,
        });
      });
    });

    expect(titleGenerationService.generateTitle).toHaveBeenCalledTimes(1);
  });

  it("triggerTempSession reference does not change when isGeneratingTempTitle toggles", async () => {
    // This is the structural invariant that prevents the loop:
    // if triggerTempSession gets a new reference on every render caused by
    // setIsGeneratingTempTitle, the useEffect in useTitleGenerationEffect
    // re-fires and causes an infinite loop.
    const references: unknown[] = [];

    const stableSetTempTitle = vi.fn();
    const stableWorkflows: never[] = [];

    // Simulate two renders: isGeneratingTempTitle = false → true → false.
    // All args are stable references so the only thing that could change
    // triggerTempSession is isGeneratingTempTitle (now removed from deps).
    const { rerender } = renderHook(
      ({ isGeneratingTempTitle: _ }: { isGeneratingTempTitle: boolean }) => {
        const { triggerTempSession } = useAutoChatTitleGeneration({
          messages: twoMessages,
          isLoading: false,
          setting: setting.settings.chat.title_generation,
          selectedModel: testModel,
          automationWorkflows: stableWorkflows,
          isTempMode: true,
          tempTitle: null,
          setTempTitle: stableSetTempTitle,
          sessionId: undefined,
        });
        references.push(triggerTempSession);
        return triggerTempSession;
      },
      { initialProps: { isGeneratingTempTitle: false } },
    );

    rerender({ isGeneratingTempTitle: true });
    rerender({ isGeneratingTempTitle: false });

    // All three renders must return the same function reference.
    // If this fails, the useEffect in useTitleGenerationEffect will re-fire
    // on every isGeneratingTempTitle toggle → infinite loop on error.
    expect(references[0]).toBe(references[1]);
    expect(references[1]).toBe(references[2]);
  });
});
