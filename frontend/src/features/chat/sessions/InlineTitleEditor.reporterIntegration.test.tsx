import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { I18nextProvider } from "react-i18next";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { NotificationProvider, useNotificationHistory } from "@/features/notifications/NotificationProvider";
import i18n from "@/lib/i18n";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { InlineTitleEditor } from "./InlineTitleEditor";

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
    generateMultipleTitles: vi.fn(),
  },
}));

const { runWithModelLeaseMock } = vi.hoisted(() => ({
  runWithModelLeaseMock: vi.fn((_model: unknown, operation: () => Promise<unknown>) => operation()),
}));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({ runWithModelLease: runWithModelLeaseMock }),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({ availableModels: [] }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: USER_SETTING_DEFAULTS,
  }),
}));

const messages: Message[] = [
  createTestMessage({ id: "msg-1", role: "user", text: "hello" }),
  createTestMessage({ id: "msg-2", role: "assistant", text: "hi" }),
];

const HistoryProbe = () => {
  const history = useNotificationHistory();
  return <output data-testid="history">{JSON.stringify(history[0]?.details?.context ?? null)}</output>;
};

const renderEditor = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <NotificationProvider>
          <HistoryProbe />
          <InlineTitleEditor
            title={{ currentTitle: "My session", fallbackTitle: "Untitled" }}
            context={{
              sessionId: buildSessionId("session-1"),
              canSendMessage: true,
              selectedModel: trustedWireModelId("gpt-4"),
            }}
            generation={{ messages }}
          />
        </NotificationProvider>
      </QueryClientProvider>
    </I18nextProvider>,
  );
};

describe("InlineTitleEditor manual multiple-title reporter integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows the recognized client code's translated reason as the toast body for a manual generation failure", async () => {
    vi.mocked(titleGenerationService.generateMultipleTitles).mockRejectedValueOnce(
      new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED, undefined, { messageCount: 0 }),
    );
    const user = userEvent.setup();
    renderEditor();

    await user.click(screen.getByTitle("Generate title options"));

    expect(toast.error).toHaveBeenCalledWith("Add a message before generating a title.", expect.anything());
    expect(toast.error).not.toHaveBeenCalledWith(i18n.t("chat.sessions.titleGenerateError"), expect.anything());
    expect(screen.getByTestId("history")).toHaveTextContent('{"messageCount":0}');
  });

  it("falls back to the fixed operation message for an unrecognized manual generation failure", async () => {
    vi.mocked(titleGenerationService.generateMultipleTitles).mockRejectedValueOnce(new Error("network exploded"));
    const user = userEvent.setup();
    renderEditor();

    await user.click(screen.getByTitle("Generate title options"));

    expect(toast.error).toHaveBeenCalledWith(i18n.t("chat.sessions.titleGenerateError"), expect.anything());
  });
});
