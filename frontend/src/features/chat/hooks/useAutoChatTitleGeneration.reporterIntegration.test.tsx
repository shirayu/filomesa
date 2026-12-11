import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { NotificationProvider, useNotificationHistory } from "@/features/notifications/NotificationProvider";
import i18n from "@/lib/i18n";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { useAutoChatTitleGeneration } from "./useAutoChatTitleGeneration";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

vi.mock("../services/titleGenerationService", () => ({
  titleGenerationService: {
    generateTitle: vi.fn(),
  },
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: {
      auto_title_generation_prompt: "Generate a concise title",
    },
  }),
}));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({ runWithModelLease: (_model: unknown, operation: () => Promise<unknown>) => operation() }),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({ availableModels: [] }),
}));

const testModel = trustedWireModelId("gpt-4");

const messages = (): Message[] => [
  createTestMessage({ id: "msg-1", role: "user", text: "hello" }),
  createTestMessage({ id: "msg-2", role: "assistant", text: "hi" }),
];

const HistoryProbe = () => {
  const history = useNotificationHistory();
  return <output data-testid="history">{JSON.stringify(history[0]?.details?.context ?? null)}</output>;
};

const createWrapper = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return ({ children }: { children: ReactNode }) => (
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <NotificationProvider>
          <HistoryProbe />
          {children}
        </NotificationProvider>
      </QueryClientProvider>
    </I18nextProvider>
  );
};

const defaultArgs: Parameters<typeof useAutoChatTitleGeneration>[0] = {
  messages: messages(),
  isLoading: false,
  setting: {
    auto_title_generation_enabled: true,
    title_generation_media_enabled: false,
    title_generation_model_enabled: false,
    title_generation_model_id: null,
    auto_title_generation_prompt: "Generate a concise title",
  },
  selectedModel: testModel,
  automationWorkflows: [],
  isTempMode: true,
  tempTitle: null,
  setTempTitle: vi.fn(),
  sessionId: buildSessionId("session-1"),
};

describe("useAutoChatTitleGeneration production reporter integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows the recognized client code's translated reason as the toast body, not the fixed operation message", async () => {
    vi.mocked(titleGenerationService.generateTitle).mockRejectedValueOnce(
      new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_NO_VALID_CANDIDATES, undefined, { candidateCount: 0 }),
    );
    const { result } = renderHook(() => useAutoChatTitleGeneration({ ...defaultArgs, setTempTitle: vi.fn() }), {
      wrapper: createWrapper(),
    });

    await act(async () => {
      await result.current.triggerTempSession();
    });

    expect(toast.error).toHaveBeenCalledWith(
      "None of the generated titles were usable. Please try again.",
      expect.anything(),
    );
    expect(toast.error).not.toHaveBeenCalledWith(i18n.t("chat.sessions.titleGenerateError"), expect.anything());
    expect(screen.getByTestId("history")).toHaveTextContent('{"candidateCount":0}');
  });

  it("falls back to the fixed operation message for an unrecognized failure", async () => {
    vi.mocked(titleGenerationService.generateTitle).mockRejectedValueOnce(new Error("network exploded"));
    const { result } = renderHook(() => useAutoChatTitleGeneration({ ...defaultArgs, setTempTitle: vi.fn() }), {
      wrapper: createWrapper(),
    });

    await act(async () => {
      await result.current.triggerTempSession();
    });

    expect(toast.error).toHaveBeenCalledWith(i18n.t("chat.sessions.titleGenerateError"), expect.anything());
  });
});
