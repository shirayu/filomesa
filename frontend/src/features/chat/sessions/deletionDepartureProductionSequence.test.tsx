import { QueryClient, QueryClientProvider, type UseMutationResult } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, useState } from "react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter, useLocation, useNavigate } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useStopStreamState } from "@/features/chat/hooks/useChatStreaming.stop.hook";
import i18n from "@/lib/i18n";
import type { CrossTabEventEnvelope, CrossTabEventFor } from "@/services/crossTabEvents";
import { buildActionId, buildMessageId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult } from "@/test/utils/test-utils";
import { parseCrossTabEventId, parseCrossTabSourceId } from "@/types/semantic-types.gen";
import { ChatSessionList } from "./ChatSessionList";
import { resetChatSaveCoordinatorForTest } from "./chatSaveCoordinator";
import { DeleteSessionDialog } from "./DeleteSessionDialog";
import {
  behaviorReceipt,
  consumeEffectReceipt,
  consumeFailureReceipt,
  createSessionsResult,
  createSuccessfulDeleteMutation,
  expectDepartureCommand,
  expectDepartureEffects,
  observedCallerSequenceKeys,
  observeEffectReceipt,
  observeFailureReceipt,
  seedAllDepartureSurfaces,
  sessionOne,
  sessionTwo,
} from "./deletionDepartureProductionSequence.test.helpers";
import { InlineTitleEditor } from "./InlineTitleEditor";
import { SessionDepartureProvider } from "./sessionDepartureManager";
import { useChatCrossTabSessionSync } from "./useChatCrossTabSessionSync";
import { useChatSessionDeparture } from "./useChatSessionDeparture";

const { departureCalls, reconciliationCancellationCalls } = vi.hoisted(() => {
  const departureCalls: Array<{ sessionId: string; reason: string }> = [];
  const reconciliationCancellationCalls: string[] = [];
  return { departureCalls, reconciliationCancellationCalls };
});
vi.mock("./sessionDeparture", async () => {
  const actual = await vi.importActual<typeof import("./sessionDeparture")>("./sessionDeparture");
  return {
    ...actual,
    createSessionDepartureCommand: vi.fn((effects: Parameters<typeof actual.createSessionDepartureCommand>[0]) => {
      const command = actual.createSessionDepartureCommand(effects);
      return (sessionId: Parameters<typeof command>[0], reason: Parameters<typeof command>[1]) => {
        departureCalls.push({ sessionId, reason });
        command(sessionId, reason);
      };
    }),
  };
});
vi.mock("./runtimeReconciliationFacade", async () => {
  const actual = await vi.importActual<typeof import("./runtimeReconciliationFacade")>("./runtimeReconciliationFacade");
  return {
    ...actual,
    cancelReconciliation: vi.fn((sessionId) => {
      reconciliationCancellationCalls.push(sessionId);
      actual.cancelReconciliation(sessionId);
    }),
  };
});
type DeletedHandler = (event: CrossTabEventEnvelope<CrossTabEventFor<"chat.session.deleted">>) => void;
const { mockUseChatSessions, mockUseDeleteChatSession, mockStopStream, deletedHandlers, subscribeMock } = vi.hoisted(
  () => {
    const handlers = new Set<DeletedHandler>();
    const subscribe = vi.fn((_type: "chat.session.deleted", handler: DeletedHandler) => {
      handlers.add(handler);
      return () => handlers.delete(handler);
    });
    return {
      mockUseChatSessions: vi.fn(),
      mockUseDeleteChatSession: vi.fn(),
      mockStopStream: vi.fn(),
      deletedHandlers: handlers,
      subscribeMock: subscribe,
    };
  },
);
vi.mock("./useChatSessionQueries", async () => {
  const actual = await vi.importActual<typeof import("./useChatSessionQueries")>("./useChatSessionQueries");
  return {
    ...actual,
    useInfiniteChatSessionList: mockUseChatSessions,
    useDeleteChatSession: mockUseDeleteChatSession,
    useUpdateChatSessionTitle: () => ({ mutate: vi.fn(), isPending: false }),
  };
});
vi.mock("./useChatSessionTitleQueries", () => ({
  useGenerateMultipleTitles: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock("virtua", async () => import("@/test/mocks/virtua"));

vi.mock("@/hooks/useTempChatNavigationGuard", () => ({
  useTempChatNavigationGuard: () => ({ confirmNavigation: (action: () => void) => action() }),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({ formatDisplay: (value: string) => value }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleSuccess: vi.fn(), handleError: vi.fn() }),
}));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { subscribe: subscribeMock },
}));

vi.mock("./chatSessionService", () => ({
  chatSessionService: { stopStream: mockStopStream },
}));

const Owner = ({ sessionId, clearChat }: { sessionId: typeof sessionOne; clearChat: () => void }) => {
  const [currentSessionId, setCurrentSessionId] = useState<typeof sessionOne | undefined>(sessionId);
  const { registerClearChat } = useChatSessionDeparture(currentSessionId, setCurrentSessionId);

  useEffect(() => registerClearChat(clearChat), [clearChat, registerClearChat]);

  return <div data-testid="current-session">{currentSessionId ?? "none"}</div>;
};

const LocationProbe = () => {
  const location = useLocation();
  return <div data-testid="location">{location.pathname}</div>;
};

const TestProviders = ({
  queryClient,
  sessionId,
  clearChat,
  includeOwner = true,
  children,
}: {
  queryClient: QueryClient;
  sessionId: typeof sessionOne;
  clearChat: () => void;
  includeOwner?: boolean;
  children: React.ReactNode;
}) => (
  <I18nextProvider i18n={i18n}>
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/chat/${sessionId}`]}>
        <SessionDepartureProvider>
          {includeOwner ? <Owner sessionId={sessionId} clearChat={clearChat} /> : null}
          <LocationProbe />
          {children}
        </SessionDepartureProvider>
      </MemoryRouter>
    </QueryClientProvider>
  </I18nextProvider>
);

const publishDeleted = (sessionId: typeof sessionOne) => {
  for (const handler of deletedHandlers) {
    handler({
      crossTabEventId: parseCrossTabEventId("event-2"),
      sourceTabId: parseCrossTabSourceId("tab-a"),
      type: "chat.session.deleted",
      createdAt: 1,
      payload: { sessionId },
    });
  }
};

const CrossTabCaller = ({
  queryClient,
  sessionId,
  isStreaming,
}: {
  queryClient: QueryClient;
  sessionId: typeof sessionOne;
  isStreaming: boolean;
}) => {
  const navigate = useNavigate();
  const clearChat = vi.fn();
  useChatCrossTabSessionSync({
    queryClient,
    currentSessionId: sessionId,
    isStreaming,
    navigate,
    setCurrentSessionId: vi.fn(),
    clearChat,
  });
  return null;
};

const StopCaller = ({
  clearChat,
  queryClient,
  sessionId,
}: {
  clearChat: () => void;
  queryClient: QueryClient;
  sessionId: typeof sessionOne;
}) => {
  const [currentSessionId, setCurrentSessionId] = useState<typeof sessionOne | undefined>(sessionId);
  const { onSessionGone, registerClearChat } = useChatSessionDeparture(currentSessionId, setCurrentSessionId);
  useEffect(() => registerClearChat(clearChat), [clearChat, registerClearChat]);
  const { stopMessage } = useStopStreamState({
    currentSessionId,
    streamingMessageId: buildMessageId("assistant-1"),
    streamingActionId: buildActionId("action-1"),
    isLoading: true,
    abortLocalStream: vi.fn(),
    onSessionGone,
    onStopError: vi.fn(),
    queryClient,
  });
  return (
    <>
      <div data-testid="current-session">{currentSessionId ?? "none"}</div>
      <button type="button" onClick={() => void stopMessage()}>
        stop
      </button>
    </>
  );
};

const prepareQueryClient = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const removeQueries = vi.spyOn(queryClient, "removeQueries");
  return { queryClient, removeQueries };
};

describe("deletion departure production sequences", () => {
  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
    mockUseChatSessions.mockReset();
    mockUseDeleteChatSession.mockReset();
    mockStopStream.mockReset();
    deletedHandlers.clear();
    subscribeMock.mockClear();
    departureCalls.length = 0;
    reconciliationCancellationCalls.length = 0;
    mockUseChatSessions.mockReturnValue(createSessionsResult());
    mockUseDeleteChatSession.mockReturnValue(createMockMutationResult({ mutate: vi.fn() }));
  });

  it.each([
    ["production.local-sidebar.delete.active", sessionOne, true],
    ["production.local-sidebar.delete.non-active", sessionTwo, false],
  ] as const)("executes %s through the real sidebar caller", async (_sequenceId, targetSessionId, active) => {
    consumeEffectReceipt(_sequenceId);
    const { queryClient, removeQueries } = prepareQueryClient();
    const clearChat = vi.fn();
    await seedAllDepartureSurfaces(queryClient);
    const user = userEvent.setup();

    const mutate = createSuccessfulDeleteMutation(queryClient);
    mockUseDeleteChatSession.mockReturnValue(createMockMutationResult<unknown, Error, typeof sessionOne>({ mutate }));

    render(
      <TestProviders queryClient={queryClient} sessionId={sessionOne} clearChat={clearChat}>
        <ChatSessionList />
      </TestProviders>,
    );

    const targetIndex = targetSessionId === sessionOne ? 0 : 1;
    await user.click(screen.getAllByTitle("Delete session")[targetIndex]);
    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    expect(mutate).toHaveBeenCalledWith(targetSessionId, expect.any(Object));
    expectDepartureEffects(queryClient, targetSessionId, active, reconciliationCancellationCalls);
    expectDepartureCommand(departureCalls, targetSessionId);
    expect(clearChat).toHaveBeenCalledTimes(active ? 1 : 0);

    const removeCallsAfterFirstDeparture = removeQueries.mock.calls.length;
    const cancellationCallsAfterFirstDeparture = reconciliationCancellationCalls.length;
    const clearChatCallsAfterFirstDeparture = clearChat.mock.calls.length;
    await user.click(screen.getAllByTitle("Delete session")[targetIndex]);
    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    expect(departureCalls.filter((call) => call.sessionId === targetSessionId)).toHaveLength(2);
    expect(removeQueries.mock.calls.length).toBe(removeCallsAfterFirstDeparture);
    expect(reconciliationCancellationCalls.length).toBe(cancellationCallsAfterFirstDeparture);
    expect(clearChat.mock.calls.length).toBe(clearChatCallsAfterFirstDeparture);
    expectDepartureEffects(queryClient, targetSessionId, active, reconciliationCancellationCalls);
    observeEffectReceipt(
      _sequenceId,
      removeQueries,
      targetSessionId,
      active,
      "non-effect",
      "non-effect",
      reconciliationCancellationCalls,
    );
  });

  it.each([
    ["production.local-inline-title.delete.active", sessionOne, true],
    ["production.local-inline-title.delete.non-active", sessionTwo, false],
  ] as const)("executes %s through the real inline title caller", async (_sequenceId, targetSessionId, active) => {
    consumeEffectReceipt(_sequenceId);
    const { queryClient, removeQueries } = prepareQueryClient();
    const clearChat = vi.fn();
    await seedAllDepartureSurfaces(queryClient);
    const user = userEvent.setup();

    const mutate = createSuccessfulDeleteMutation(queryClient);
    mockUseDeleteChatSession.mockReturnValue(createMockMutationResult<unknown, Error, typeof sessionOne>({ mutate }));

    render(
      <TestProviders queryClient={queryClient} sessionId={sessionOne} clearChat={clearChat}>
        <InlineTitleEditor
          title={{ currentTitle: "Title", fallbackTitle: "Fallback" }}
          context={{ sessionId: targetSessionId, canSendMessage: true, selectedModel: null }}
        />
      </TestProviders>,
    );

    await user.click(screen.getByTitle("Delete session"));
    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    expect(mutate).toHaveBeenCalledWith(targetSessionId, expect.any(Object));
    expectDepartureEffects(queryClient, targetSessionId, active, reconciliationCancellationCalls);
    expectDepartureCommand(departureCalls, targetSessionId);
    expect(clearChat).toHaveBeenCalledTimes(active ? 1 : 0);

    const removeCallsAfterFirstDeparture = removeQueries.mock.calls.length;
    const cancellationCallsAfterFirstDeparture = reconciliationCancellationCalls.length;
    const clearChatCallsAfterFirstDeparture = clearChat.mock.calls.length;
    await user.click(screen.getByTitle("Delete session"));
    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    expect(departureCalls.filter((call) => call.sessionId === targetSessionId)).toHaveLength(2);
    expect(removeQueries.mock.calls.length).toBe(removeCallsAfterFirstDeparture);
    expect(reconciliationCancellationCalls.length).toBe(cancellationCallsAfterFirstDeparture);
    expect(clearChat.mock.calls.length).toBe(clearChatCallsAfterFirstDeparture);
    expectDepartureEffects(queryClient, targetSessionId, active, reconciliationCancellationCalls);
    observeEffectReceipt(
      _sequenceId,
      removeQueries,
      targetSessionId,
      active,
      "non-effect",
      "non-effect",
      reconciliationCancellationCalls,
    );
  });

  it.each([
    ["production.cross-tab.delete.active.idle", false, sessionOne, true],
    ["production.cross-tab.delete.active.deferred", true, sessionOne, true],
    ["production.cross-tab.delete.non-active", false, sessionTwo, false],
  ] as const)(
    "executes %s through the real event subscriber",
    async (_sequenceId, isStreaming, targetSessionId, active) => {
      consumeEffectReceipt(_sequenceId);
      const { queryClient, removeQueries } = prepareQueryClient();
      const clearChat = vi.fn();
      await seedAllDepartureSurfaces(queryClient);

      const { rerender } = render(
        <TestProviders queryClient={queryClient} sessionId={sessionOne} clearChat={clearChat}>
          <CrossTabCaller queryClient={queryClient} sessionId={sessionOne} isStreaming={isStreaming} />
        </TestProviders>,
      );

      act(() => {
        publishDeleted(targetSessionId);
        publishDeleted(targetSessionId);
      });
      if (isStreaming) {
        expect(screen.getByTestId("current-session")).toHaveTextContent(sessionOne);
        rerender(
          <TestProviders queryClient={queryClient} sessionId={sessionOne} clearChat={clearChat}>
            <CrossTabCaller queryClient={queryClient} sessionId={sessionOne} isStreaming={false} />
          </TestProviders>,
        );
      }

      await waitFor(() =>
        expectDepartureEffects(queryClient, targetSessionId, active, reconciliationCancellationCalls),
      );
      expectDepartureCommand(departureCalls, targetSessionId);
      expect(clearChat).toHaveBeenCalledTimes(active ? 1 : 0);
      expect(reconciliationCancellationCalls).toHaveLength(1);
      observeEffectReceipt(
        _sequenceId,
        removeQueries,
        targetSessionId,
        active,
        "non-effect",
        "non-effect",
        reconciliationCancellationCalls,
      );
    },
  );

  it("keeps duplicate cross-tab deletion at one production departure", async () => {
    consumeEffectReceipt("production.cross-tab.delete.active.idle");
    const { queryClient, removeQueries } = prepareQueryClient();
    const clearChat = vi.fn();
    await seedAllDepartureSurfaces(queryClient);

    render(
      <TestProviders queryClient={queryClient} sessionId={sessionOne} clearChat={clearChat}>
        <CrossTabCaller queryClient={queryClient} sessionId={sessionOne} isStreaming={false} />
      </TestProviders>,
    );

    act(() => {
      publishDeleted(sessionOne);
      publishDeleted(sessionOne);
    });

    expect(queryClient.removeQueries).toHaveBeenCalledTimes(3);
    expect(clearChat).toHaveBeenCalledTimes(1);
    expect(departureCalls.filter((call) => call.sessionId === sessionOne)).toHaveLength(2);
    expect(reconciliationCancellationCalls).toEqual([sessionOne]);
    observeEffectReceipt(
      "production.cross-tab.delete.active.idle",
      removeQueries,
      sessionOne,
      true,
      "non-effect",
      "non-effect",
      reconciliationCancellationCalls,
    );
  });

  it("executes terminal-session-deleted through the real Stop hook and page owner", async () => {
    consumeEffectReceipt("production.stop.session-gone");
    const { queryClient, removeQueries } = prepareQueryClient();
    const clearChat = vi.fn();
    await seedAllDepartureSurfaces(queryClient);
    mockStopStream.mockResolvedValue({ status: "terminal-session-deleted" });

    const user = userEvent.setup();
    render(
      <TestProviders queryClient={queryClient} sessionId={sessionOne} clearChat={clearChat} includeOwner={false}>
        <StopCaller clearChat={clearChat} queryClient={queryClient} sessionId={sessionOne} />
      </TestProviders>,
    );

    await user.click(screen.getByRole("button", { name: "stop" }));
    await waitFor(() => expectDepartureEffects(queryClient, sessionOne, true, reconciliationCancellationCalls));
    expectDepartureCommand(departureCalls, sessionOne);
    expect(mockStopStream).toHaveBeenCalledWith(sessionOne, expect.any(String), expect.any(String));
    expect(clearChat).toHaveBeenCalledTimes(1);

    const removeCallsAfterFirstDeparture = removeQueries.mock.calls.length;
    const cancellationCallsAfterFirstDeparture = reconciliationCancellationCalls.length;
    await user.click(screen.getByRole("button", { name: "stop" }));
    expect(removeQueries.mock.calls.length).toBe(removeCallsAfterFirstDeparture);
    expect(reconciliationCancellationCalls.length).toBe(cancellationCallsAfterFirstDeparture);
    expect(clearChat).toHaveBeenCalledTimes(1);
    observeEffectReceipt(
      "production.stop.session-gone",
      removeQueries,
      sessionOne,
      true,
      "non-effect",
      "non-effect",
      reconciliationCancellationCalls,
    );
  });

  it("keeps every owned surface unchanged when the real delete mutation fails", async () => {
    consumeFailureReceipt("production.local-delete.failed");
    const { queryClient, removeQueries } = prepareQueryClient();
    const clearChat = vi.fn();
    await seedAllDepartureSurfaces(queryClient);
    const mutate: UseMutationResult<unknown, unknown, typeof sessionOne>["mutate"] = vi.fn((_sessionId, options) => {
      options?.onError?.(new Error("delete failed"), _sessionId, undefined, { client: queryClient, meta: undefined });
    });
    mockUseDeleteChatSession.mockReturnValue(createMockMutationResult<unknown, unknown, typeof sessionOne>({ mutate }));

    const user = userEvent.setup();
    render(
      <TestProviders queryClient={queryClient} sessionId={sessionOne} clearChat={clearChat}>
        <DeleteSessionDialog open={true} onOpenChange={vi.fn()} sessionId={sessionOne} />
      </TestProviders>,
    );

    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    expect(mutate).toHaveBeenCalledWith(sessionOne, expect.any(Object));
    expect(queryClient.removeQueries).not.toHaveBeenCalled();
    expect(departureCalls).toHaveLength(0);
    expect(reconciliationCancellationCalls).toHaveLength(0);
    expect(clearChat).not.toHaveBeenCalled();
    expect(screen.getByTestId("current-session")).toHaveTextContent(sessionOne);
    expect(screen.getByTestId("location")).toHaveTextContent(`/chat/${sessionOne}`);
    observeFailureReceipt(removeQueries, sessionOne, reconciliationCancellationCalls);
  });

  it("consumes every reviewed production and failure sequence exactly once", () => {
    expect(observedCallerSequenceKeys).toEqual(
      new Set([
        ...behaviorReceipt.rows.map((row) => row.caller_sequence_id),
        ...behaviorReceipt.failure_rows.map((row) => row.caller_sequence_id),
      ]),
    );
  });
});
