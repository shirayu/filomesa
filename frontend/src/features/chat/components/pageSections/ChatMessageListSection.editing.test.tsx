import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { type PropsWithChildren, useCallback, useRef, useState } from "react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import { buildReconciliationEpisodeGeneration, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("virtua", () => ({
  VList: ({ children, data, ...props }: PropsWithChildren<{ className?: string; data?: unknown }>) => (
    <div data-testid="vlist" {...(props.className ? { className: props.className } : {})}>
      {(() => {
        const childArray = Array.isArray(children) ? children : [children];
        const renderChild = childArray.find((child) => typeof child === "function");
        const otherChildren = childArray.filter((child) => typeof child !== "function");

        if (typeof renderChild === "function" && Array.isArray(data)) {
          return [...data.map((item, index) => renderChild(item, index)), ...otherChildren];
        }

        return children;
      })()}
    </div>
  ),
}));

import { createRemotePresentationIdentity } from "../../facade/remotePresentationContract";
import type { SessionHistorySyncMark } from "../../facade/useChatPageEffects.sessionHistory";
import { applySettledHistory } from "../../facade/useChatPageEffects.sessionHistory.presentationGate";
import { buildChatHistoryResponse } from "../../facade/useChatPageEffects.testUtils";
import {
  CHAT_SESSION_PRESENTATION_STATUS,
  useChatSessionPresentationStatus,
} from "../../facade/useChatSessionLifecycle.presentationStatus";
import { createProps, createTestMessage } from "../../messages/__tests__/MessageList.test-setup";
import { createTestApiMessage } from "../../test-utils/builders";
import { ChatMessageListSection } from "./ChatMessageListSection";

beforeAll(() => {
  Object.defineProperty(window.HTMLElement.prototype, "scrollIntoView", {
    configurable: true,
    value: vi.fn(),
  });
});

describe("ChatMessageListSection editing", () => {
  it("opens the real inline editor after production history apply removes the safety board", async () => {
    const user = userEvent.setup();
    const sessionId = buildSessionId("editing-session");
    const message = createTestMessage({ id: "message-1", role: "user", text: "Original content" });
    const historyData = buildChatHistoryResponse({ id: sessionId }, [
      createTestApiMessage({
        id: "message-1",
        role: "user",
        text: "Original content",
        session_id: "editing-session",
      }),
    ]);
    const historyIdentity = createRemotePresentationIdentity(historyData.runtime_history);

    // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
    const HistoryApplyHarness = () => {
      const [messages, setMessages] = useState<Message[]>([message]);
      const [syncMarkSnapshot, setSyncMarkSnapshot] = useState<SessionHistorySyncMark | null>(null);
      const lastSyncedSessionKeyRef = useRef<SessionHistorySyncMark | null>(null);
      const pendingActiveMessageIdAfterDeleteRef = useRef<Message["id"] | null | undefined>(undefined);
      const preservedActiveMessageIdRef = useRef<Message["id"] | null | undefined>(undefined);
      const applyHistory = useCallback(() => {
        const outcome = applySettledHistory(
          historyIdentity,
          {
            sessionId,
            historyData,
            isLoading: false,
            boundaryKey: createChatBoundaryKeyForSessionState({ isTempMode: false, currentSessionId: sessionId }),
            activeMessageId: message.id,
            lastSyncedSessionKeyRef,
            onSessionHistorySyncMarkChange: setSyncMarkSnapshot,
            loadChatHistory: () => setMessages([message]),
            pendingActiveMessageIdAfterDeleteRef,
            preservedActiveMessageIdRef,
          },
          {
            reconciliationTriggerReason: "route",
            settledIdentity: historyIdentity,
            episodeGeneration: buildReconciliationEpisodeGeneration(1),
          },
        );
        expect(outcome).toBe("applied");
      }, []);
      const sessionIdentityStateRef = useRef({ previousSessionId: sessionId, promotingSessionId: undefined });
      const presentationStatus = useChatSessionPresentationStatus({
        sessionId,
        isTempMode: false,
        historyData,
        historyError: null,
        syncMarkSnapshot,
        sessionIdentityStateRef,
      });

      return (
        <>
          <button type="button" onClick={applyHistory}>
            Apply history
          </button>
          <ChatMessageListSection
            {...createProps(messages)}
            isTempMode={false}
            structuredOutputActive={false}
            switchIndicator={
              presentationStatus === CHAT_SESSION_PRESENTATION_STATUS.loading
                ? { label: "Loading session..." }
                : undefined
            }
          />
        </>
      );
    };

    render(<HistoryApplyHarness />);

    expect(screen.getByText("Loading session...")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "chat.actions.edit" })).not.toBeInTheDocument();
    await user.click(screen.getByText("Loading session..."));
    expect(screen.queryByRole("textbox", { name: "chat.actions.edit" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Apply history" }));
    expect(screen.queryByText("Loading session...")).not.toBeInTheDocument();

    await user.click(screen.getByText("Original content"));
    expect(await screen.findByRole("textbox", { name: "chat.actions.edit" })).toHaveValue("Original content");
  });
});
