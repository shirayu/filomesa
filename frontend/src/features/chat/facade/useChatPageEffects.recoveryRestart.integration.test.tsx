import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import {
  CHAT_SESSION_CHANGED_MUTATION,
  CHAT_SESSION_GENERATION_PHASE,
  type ChatSessionGenerationPhase,
  CROSS_TAB_EVENT_TYPE,
  type CrossTabEventEnvelope,
  type CrossTabEventFor,
  type CrossTabEventType,
} from "@/services/crossTabEvents";
import { apiResponse } from "@/test/utils/api-response";
import {
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import {
  getChatSessionMetadataApiSessionsSessionIdMetadataGet,
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet,
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet,
  probeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGet,
} from "@/types/api/sdk.gen";
import type { RuntimeHistorySettledResponse, RuntimeHistoryUnsettled } from "@/types/api/types.gen";
import {
  parseCrossTabEventId,
  parseCrossTabSourceId,
  parseGenerationEpisodeId,
  type SessionId,
  trustedDurationMilliseconds,
} from "@/types/semantic-types.gen";
import {
  closeSessionMutationGate,
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "../sessions/chatSaveCoordinator";
import { resetRuntimeHistoryApplyOwnerForTests } from "../sessions/runtimeHistoryApplyOwner";
import {
  getSessionMutationRecoverySnapshot,
  resetRuntimeReconciliationFacadeForTests,
} from "../sessions/runtimeReconciliationFacade";
import { resetRuntimeUpgradeOwnerForTests } from "../sessions/runtimeReconciliationUpgradeOwner";
import { useChatCrossTabGenerationHint } from "../sessions/useChatCrossTabGenerationHint";
import { useChatHistory } from "../sessions/useChatHistory";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  buildChatHistoryResponse,
  buildMessage,
  buildSessionResponse,
  createParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

type Handler = (event: CrossTabEventEnvelope<CrossTabEventFor<CrossTabEventType>>) => void;
const handlers = vi.hoisted(() => new Map<string, Set<Handler>>());

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    subscribe: (type: string, handler: Handler) => {
      const bucket = handlers.get(type) ?? new Set<Handler>();
      bucket.add(handler);
      handlers.set(type, bucket);
      return () => bucket.delete(handler);
    },
  },
}));
vi.mock("@/hooks/auth/authRecoveryService", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/hooks/auth/authRecoveryService")>();
  return { ...actual, authRecoveryService: actual.createAuthRecoveryService() };
});
vi.mock("@/lib/api-client", () => ({ apiClient: { mock: true } }));
vi.mock("@/types/api/sdk.gen", () => ({
  getChatSessionMetadataApiSessionsSessionIdMetadataGet: vi.fn(),
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet: vi.fn(),
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet: vi.fn(),
  probeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGet: vi.fn(),
}));
vi.mock("@/features/chat/sessions/sessionDepartureManager", () => ({
  useOptionalSessionDepartureManager: () => ({ command: vi.fn() }),
}));

const sessionA = buildSessionId("session-a");
const sessionB = buildSessionId("session-b");
const episodeId = parseGenerationEpisodeId("episode-1");

const dispatch = (event: CrossTabEventEnvelope<CrossTabEventFor<CrossTabEventType>>) => {
  for (const handler of handlers.get(event.type) ?? []) handler(event);
};

const envelopeBase = () => ({
  crossTabEventId: parseCrossTabEventId(`event-${nextEventNumber++}`),
  sourceTabId: parseCrossTabSourceId("other-tab"),
  createdAt: 1,
});
let nextEventNumber = 0;

const publishChanged = (sessionId: SessionId) =>
  dispatch({
    ...envelopeBase(),
    type: CROSS_TAB_EVENT_TYPE.CHAT_SESSION_CHANGED,
    payload: { sessionId, mutation: CHAT_SESSION_CHANGED_MUTATION.SAVED },
  });

const publishGeneration = (sessionId: SessionId, phase: ChatSessionGenerationPhase) =>
  dispatch({
    ...envelopeBase(),
    type: CROSS_TAB_EVENT_TYPE.CHAT_SESSION_GENERATION_STATE,
    payload: { sessionId, episodeId, phase },
  });

const baseMessages = (sessionId: SessionId, answer: string) => [
  { ...buildMessage("root", null, "user", "question"), session_id: sessionId },
  { ...buildMessage("answer", "root", "assistant", answer), session_id: sessionId },
];

const historyFor = (sessionId: SessionId, revision: number, answer: string) =>
  buildChatHistoryResponse(
    buildSessionResponse(sessionId, { revision: buildSessionRevision(revision) }),
    baseMessages(sessionId, answer),
    {
      settlement_generation: buildSettlementGeneration(revision),
      selection: { kind: "selected-leaf", message_id: buildMessageId("answer") },
    },
  );

const settledFor = (sessionId: SessionId, revision: number, answer: string): RuntimeHistorySettledResponse =>
  historyFor(sessionId, revision, answer).runtime_history;

const unsettledFor = (sessionId: SessionId): RuntimeHistoryUnsettled => ({
  status: "unsettled",
  session_id: sessionId,
  retry_deadline_utc: new Date(Date.now() + 60_000).toISOString(),
  minimum_retry_after_ms: trustedDurationMilliseconds(5_000),
});

const advance = async (milliseconds: number) => {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(milliseconds);
  });
};

describe("closed mutation gate recovery restarts through the production chain", () => {
  let queryClient: QueryClient;
  let visibilityState: DocumentVisibilityState;
  const loadChatHistory = vi.fn();

  beforeEach(() => {
    setupDomEffectTestEnv();
    vi.spyOn(Math, "random").mockReturnValue(0);
    visibilityState = "visible";
    vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibilityState);
    handlers.clear();
    loadChatHistory.mockReset();
    authRecoveryService.resetForTesting();
    resetChatSaveCoordinatorForTest();
    resetRuntimeHistoryApplyOwnerForTests();
    resetRuntimeUpgradeOwnerForTests();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: Number.POSITIVE_INFINITY } },
    });
    vi.mocked(listWorkflowExecutionLogsApiWorkflowsExecutionsGet).mockResolvedValue(
      apiResponse({ entries: [], next_cursor: null }),
    );
  });

  afterEach(() => {
    queryClient.clear();
    resetRuntimeReconciliationFacadeForTests();
    resetRuntimeUpgradeOwnerForTests();
    resetChatSaveCoordinatorForTest();
    teardownDomEffectTestEnv();
    vi.restoreAllMocks();
  });

  const mockMetadata = (revisionBySession: (id: SessionId) => number) => {
    vi.mocked(getChatSessionMetadataApiSessionsSessionIdMetadataGet).mockImplementation(async (options) =>
      apiResponse(
        buildSessionResponse(options.path.session_id, {
          revision: buildSessionRevision(revisionBySession(options.path.session_id)),
        }),
      ),
    );
  };

  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );

  const renderScreen = (initialSession: SessionId) =>
    renderHook(
      ({ sessionId }: { sessionId: SessionId }) => {
        const history = useChatHistory(sessionId);
        const hint = useChatCrossTabGenerationHint({ currentSessionId: sessionId });
        useChatPageEffects(
          createParams({
            sessionId,
            currentSessionId: sessionId,
            isLoading: false,
            historyData: history.data,
            loadChatHistory,
            queryClient,
          }),
        );
        return { history, hint };
      },
      { wrapper, initialProps: { sessionId: initialSession } },
    );

  it("opens the gate and clears the warning after another tab's generation ends and its history settles", async () => {
    mockMetadata(() => 2);
    queryClient.setQueryData(CACHE_KEYS.CHAT_HISTORY(sessionA), historyFor(sessionA, 1, "old"));
    seedSessionRevisionForTest(sessionA, 1);
    const runtimeHistory = vi
      .mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet)
      .mockResolvedValue(apiResponse(unsettledFor(sessionA)));
    const { result } = renderScreen(sessionA);
    await advance(20);

    act(() => {
      publishGeneration(sessionA, CHAT_SESSION_GENERATION_PHASE.STARTED);
      publishChanged(sessionA);
    });
    await advance(100);

    expect(result.current.hint.isRemoteGenerationActive).toBe(true);
    expect(isSessionMutationGateClosed(sessionA)).toBe(true);
    expect(getSessionMutationRecoverySnapshot(sessionA)?.phase).toBe("in-progress");

    runtimeHistory.mockResolvedValue(apiResponse(settledFor(sessionA, 2, "new answer")));
    act(() => {
      publishGeneration(sessionA, CHAT_SESSION_GENERATION_PHASE.ENDED);
    });
    act(() => {
      publishChanged(sessionA);
    });
    await advance(100);

    expect(result.current.hint.isRemoteGenerationActive).toBe(false);
    expect(isSessionMutationGateClosed(sessionA)).toBe(false);
    expect(getSessionMutationRecoverySnapshot(sessionA)).toBeNull();
    expect(JSON.stringify(loadChatHistory.mock.calls.at(-1))).toContain("new answer");
  });

  it("accepts newer settled history while the other tab's generation hint is still active", async () => {
    mockMetadata(() => 2);
    queryClient.setQueryData(CACHE_KEYS.CHAT_HISTORY(sessionA), historyFor(sessionA, 1, "old"));
    seedSessionRevisionForTest(sessionA, 1);
    vi.mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).mockResolvedValue(
      apiResponse(settledFor(sessionA, 2, "during generation")),
    );
    const { result } = renderScreen(sessionA);
    await advance(20);

    act(() => publishGeneration(sessionA, CHAT_SESSION_GENERATION_PHASE.STARTED));
    expect(result.current.hint.isRemoteGenerationActive).toBe(true);
    act(() => publishChanged(sessionA));
    expect(isSessionMutationGateClosed(sessionA)).toBe(true);
    await advance(100);

    expect(result.current.hint.isRemoteGenerationActive).toBe(true);
    expect(getExpectedSessionRevision(sessionA)).toBe(buildSessionRevision(2));
    expect(isSessionMutationGateClosed(sessionA)).toBe(false);
    expect(getSessionMutationRecoverySnapshot(sessionA)).toBeNull();
    expect(loadChatHistory.mock.lastCall?.[0]).toMatchObject([
      { role: "user", parts: [{ type: "text", text: "question" }] },
      { role: "assistant", parts: [{ type: "text", text: "during generation" }] },
    ]);
  });

  it("restarts the fetch for a recovery cancelled during its retry wait once the tab becomes visible again", async () => {
    mockMetadata(() => 2);
    queryClient.setQueryData(CACHE_KEYS.CHAT_HISTORY(sessionA), historyFor(sessionA, 1, "old"));
    seedSessionRevisionForTest(sessionA, 1);
    const runtimeHistory = vi
      .mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet)
      .mockResolvedValue(apiResponse(unsettledFor(sessionA)));
    renderScreen(sessionA);
    await advance(20);

    act(() => closeSessionMutationGate(sessionA, { reconciliationTriggerReason: "local-stream" }));
    expect(isSessionMutationGateClosed(sessionA)).toBe(true);
    expect(runtimeHistory).not.toHaveBeenCalled();
    act(() => window.dispatchEvent(new Event("focus")));
    await advance(100);
    expect(runtimeHistory).toHaveBeenCalledTimes(1);
    expect(isSessionMutationGateClosed(sessionA)).toBe(true);

    expect(getSessionMutationRecoverySnapshot(sessionA)?.phase).toBe("in-progress");
    visibilityState = "hidden";
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    await advance(100);
    expect(getSessionMutationRecoverySnapshot(sessionA)?.phase).toBe("stalled");
    expect(isSessionMutationGateClosed(sessionA)).toBe(true);
    expect(runtimeHistory).toHaveBeenCalledTimes(1);

    runtimeHistory.mockResolvedValue(apiResponse(settledFor(sessionA, 2, "after visible")));
    visibilityState = "visible";
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    await advance(100);

    expect(runtimeHistory).toHaveBeenCalledTimes(2);
    expect(runtimeHistory).toHaveBeenLastCalledWith(expect.objectContaining({ path: { session_id: sessionA } }));
    expect(isSessionMutationGateClosed(sessionA)).toBe(false);
    expect(JSON.stringify(loadChatHistory.mock.calls.at(-1))).toContain("after visible");
  });

  it("recovers a reselected session's closed gate by the first probe without further notifications", async () => {
    mockMetadata((id) => (id === sessionB ? 2 : 1));
    queryClient.setQueryData(CACHE_KEYS.CHAT_HISTORY(sessionA), historyFor(sessionA, 1, "a"));
    seedSessionRevisionForTest(sessionA, 1);
    seedSessionRevisionForTest(sessionB, 1);
    vi.mocked(probeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGet).mockImplementation(async (options) =>
      apiResponse({
        status: "settled",
        revision: buildSessionRevision(options.path.session_id === sessionB ? 2 : 1),
        settlement_generation: buildSettlementGeneration(options.path.session_id === sessionB ? 2 : 1),
      }),
    );
    // The reselect fetch finds B still unsettled and waits for its retry deadline; only the periodic
    // probe, not another notification, can restart it before that deadline.
    const runtimeHistory = vi
      .mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet)
      .mockResolvedValueOnce(apiResponse(unsettledFor(sessionB)))
      .mockResolvedValue(apiResponse(settledFor(sessionB, 2, "b new")));
    const { rerender } = renderScreen(sessionA);
    await advance(20);

    act(() => closeSessionMutationGate(sessionB));
    await advance(100);

    rerender({ sessionId: sessionB });
    await advance(20);
    expect(runtimeHistory).toHaveBeenCalledTimes(1);
    expect(isSessionMutationGateClosed(sessionB)).toBe(true);

    await advance(12_100);

    expect(runtimeHistory).toHaveBeenCalledTimes(2);
    expect(runtimeHistory).toHaveBeenLastCalledWith(expect.objectContaining({ path: { session_id: sessionB } }));
    expect(isSessionMutationGateClosed(sessionB)).toBe(false);
    expect(JSON.stringify(loadChatHistory.mock.calls.at(-1))).toContain("b new");
  });
});
