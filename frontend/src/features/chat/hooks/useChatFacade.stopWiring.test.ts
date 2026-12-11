import { QueryClient } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ChatParams } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useChatFacade } from "./useChatFacade";

const useStopStreamStateMock = vi.hoisted(() =>
  vi.fn(() => ({
    stopState: "idle" as const,
    stopMessage: vi.fn(),
    resetStopState: vi.fn(),
  })),
);

vi.mock("./useChatStreaming.stop.hook", () => ({
  useStopStreamState: useStopStreamStateMock,
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    extractErrorMessage: (error: unknown) => error,
  }),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
  },
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

describe("useChatFacade stop departure wiring", () => {
  it("passes the required session departure callback into the stop owner", () => {
    const queryClient = new QueryClient();
    const onSessionGone = vi.fn();
    const currentSessionId = buildSessionId("session-1");
    const chatParams: ChatParams = { temperature: 0.7, max_tokens: 100 };

    renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("gpt-3.5-turbo"),
        chatParams,
        chatPromptConfig: null,
        currentSessionId,
        onSessionGone,
        queryClient,
      }),
    );

    expect(useStopStreamStateMock).toHaveBeenCalledWith(
      expect.objectContaining({ currentSessionId, onSessionGone, queryClient }),
    );
  });
});
