import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { registerLocalAction, resetLocalActionLedgerForTests } from "@/features/chat/sessions/chatLocalActionLedger";
import {
  getExpectedSessionRevision,
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import type { RuntimeHistoryApplyContext } from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  buildActionId,
  buildMessageId,
  buildReconciliationEpisodeGeneration,
  buildSessionId,
  buildSessionRevision,
} from "@/test/utils/semantic-type-builders";
import {
  CHAT_SESSION_CHANGED_MUTATION,
  type ChatSessionChangedMutation,
  DURABLE_ACTION_KIND,
  PRESENTATION_ORIGIN_KIND,
} from "@/types/api/contracts.gen";
import type { RuntimeHistoryActionSettlement } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { type SessionId, trustedSettlementGeneration } from "@/types/semantic-types.gen";
import { applyPendingRemotePresentation } from "./remotePresentationApply";
import {
  createRemotePresentationIdentity,
  REMOTE_PRESENTATION_EXPECTATION_CASES,
  REMOTE_PRESENTATION_EXPECTATION_CONSUMER_KINDS,
  REMOTE_PRESENTATION_EXPECTATION_INPUT_KINDS,
  REMOTE_PRESENTATION_EXPECTATION_SLUGS,
  REMOTE_PRESENTATION_EXPECTED_ACTION_KINDS,
  REMOTE_PRESENTATION_OWNER_KINDS,
  REMOTE_PRESENTATION_PROVENANCE,
  REMOTE_PRESENTATION_PROVENANCE_KINDS,
  REMOTE_PRESENTATION_TRANSITION_KINDS,
  type RemotePresentationExpectationCase,
  type RemotePresentationExpectedAction,
  type RemotePresentationProvenance,
} from "./remotePresentationContract";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import { applySettledHistory, sessionSyncMark } from "./useChatPageEffects.sessionHistory.presentationGate";
import {
  buildChatHistoryResponse,
  buildMessage,
  buildSessionResponse,
  createMockPendingRemotePresentation,
} from "./useChatPageEffects.testUtils";
import { useChatPendingRemotePresentation } from "./useChatPendingRemotePresentation";

const sessionId = buildSessionId("session-1");
const localActionId = buildActionId("retained-partial-action");
const boundaryKey = createSessionChatBoundaryKey(sessionId);

const initialMessages = [
  buildMessage("root", null, "user", "root"),
  buildMessage("child1", "root", "assistant", "old assistant"),
];

const siblingMessages = [
  ...initialMessages,
  { ...buildMessage("sibling-user", "root", "user", "remote question"), created_at: "2026-02-20T00:01:00Z" },
  {
    ...buildMessage("sibling-assistant", "sibling-user", "assistant", "remote answer"),
    created_at: "2026-02-20T00:01:01Z",
  },
];

const appendedMessages = [
  ...initialMessages,
  { ...buildMessage("appended-user", "child1", "user", "remote question"), created_at: "2026-02-20T00:01:00Z" },
  {
    ...buildMessage("appended-assistant", "appended-user", "assistant", "remote answer"),
    created_at: "2026-02-20T00:01:01Z",
  },
];

const detachedVisibleMessages = [
  buildMessage("root", null, "user", "root"),
  { ...buildMessage("selected-user", "root", "user", "selected question"), created_at: "2026-02-20T00:01:00Z" },
  {
    ...buildMessage("selected-assistant", "selected-user", "assistant", "selected answer"),
    created_at: "2026-02-20T00:01:01Z",
  },
  { ...buildMessage("latest-user", "root", "user", "latest question"), created_at: "2026-02-20T00:02:00Z" },
  {
    ...buildMessage("latest-assistant", "latest-user", "assistant", "latest answer"),
    created_at: "2026-02-20T00:02:01Z",
  },
];

const detachedIncomingMessages = [
  ...detachedVisibleMessages,
  { ...buildMessage("remote-user", "root", "user", "remote question"), created_at: "2026-02-20T00:03:00Z" },
  {
    ...buildMessage("remote-assistant", "remote-user", "assistant", "remote answer"),
    created_at: "2026-02-20T00:03:01Z",
  },
];

interface ProductionScenarioResult {
  readonly action: RemotePresentationExpectedAction;
  readonly provenance: RemotePresentationProvenance;
}

type ProductionScenario = RemotePresentationExpectationCase & {
  readonly runProductionScenario: () => ProductionScenarioResult;
};

const historyFor = (revision: number, messages: readonly Message[]) =>
  buildChatHistoryResponse(buildSessionResponse(sessionId, { revision: buildSessionRevision(revision) }), messages, {
    selection: messages.at(-1) ? { kind: "selected-leaf", message_id: messages.at(-1)!.id! } : { kind: "empty" },
  });
const identityFor = (revision: number, messages: readonly Message[]) =>
  createRemotePresentationIdentity(historyFor(revision, messages).runtime_history);

const runSettledHistoryScenario = ({
  visibleMessages,
  incomingMessages,
  activeMessageId,
  initial,
  recordedMutation,
}: {
  readonly visibleMessages: Message[];
  readonly incomingMessages: Message[];
  readonly activeMessageId: ReturnType<typeof buildMessageId> | null;
  readonly initial: boolean;
  readonly recordedMutation?: ChatSessionChangedMutation;
}): ProductionScenarioResult => {
  const pendingRemotePresentation = createMockPendingRemotePresentation();
  const lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null> = {
    current: initial
      ? null
      : sessionSyncMark(sessionId, identityFor(1, initialMessages), REMOTE_PRESENTATION_PROVENANCE.initial),
  };
  const crossTabSessionChangeHints: React.RefObject<Map<SessionId, ChatSessionChangedMutation>> = {
    current: recordedMutation === undefined ? new Map() : new Map([[sessionId, recordedMutation]]),
  };
  const loadChatHistory = vi.fn();
  const nextIdentity = identityFor(2, incomingMessages);
  const applyContext: RuntimeHistoryApplyContext = {
    reconciliationTriggerReason: "event",
    settledIdentity: nextIdentity,
    episodeGeneration: buildReconciliationEpisodeGeneration(1),
  };

  applySettledHistory(
    nextIdentity,
    {
      sessionId,
      historyData: historyFor(2, incomingMessages),
      isLoading: false,
      boundaryKey,
      activeMessageId,
      lastSyncedSessionKeyRef,
      loadChatHistory,
      pendingActiveMessageIdAfterDeleteRef: { current: undefined },
      preservedActiveMessageIdRef: { current: undefined },
      crossTabSessionChangeHints,
      visibleMessages,
      isFollowingRef: { current: true },
      justFinishedAwaitingReconciliationRef: { current: false },
      pendingRemotePresentation,
      dirtySaveBoundaryKeyRef: { current: null },
      hasMessageEditDraftRef: { current: false },
    },
    applyContext,
  );

  const pendingCall = vi.mocked(pendingRemotePresentation.setPendingSnapshot).mock.calls[0]?.[0];
  if (pendingCall) {
    expect(loadChatHistory).not.toHaveBeenCalled();
    return { action: "pending", provenance: pendingCall.provenance };
  }

  expect(loadChatHistory).toHaveBeenCalledOnce();
  const appliedMark = lastSyncedSessionKeyRef.current;
  if (appliedMark?.kind !== "session") {
    throw new Error("Expected a session sync mark after production apply");
  }
  return { action: "auto-apply", provenance: appliedMark.provenance };
};

const runPendingApplyScenario = (): ProductionScenarioResult => {
  const historyData = historyFor(2, siblingMessages);
  const settlementGeneration = historyData.runtime_history.settlement_generation;
  const lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null> = {
    current: sessionSyncMark(sessionId, identityFor(1, initialMessages), REMOTE_PRESENTATION_PROVENANCE.unknown),
  };
  const result = applyPendingRemotePresentation({
    pendingSnapshot: {
      sessionId,
      identity: {
        session: sessionId,
        revision: buildSessionRevision(2),
        settlementGeneration,
        selection: { kind: "selected-leaf", message_id: buildMessageId("sibling-assistant") },
      },
      latestLeafId: buildMessageId("sibling-assistant"),
      provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
      displayHint: { kind: "generic" },
    },
    currentSessionId: sessionId,
    historyData,
    activeMessageId: buildMessageId("child1"),
    visibleMessages: initialMessages,
    isFollowing: true,
    isStreaming: false,
    boundaryKey,
    dirtySaveBoundaryKeyRef: { current: null },
    hasMessageEditDraftRef: { current: false },
    justFinishedAwaitingReconciliationRef: { current: false },
    lastAppliedSettlementGenerationRef: { current: null },
    lastSyncedSessionKeyRef,
    crossTabSessionChangeHintsRef: { current: new Map() },
    loadChatHistory: vi.fn(),
    clearIfConverged: vi.fn(),
  });
  expect(result).toEqual({ status: "applied" });
  const appliedMark = lastSyncedSessionKeyRef.current;
  if (appliedMark?.kind !== "session") {
    throw new Error("Expected an accepted-apply session sync mark");
  }
  return { action: "explicit-apply", provenance: appliedMark.provenance };
};

const PRODUCTION_SCENARIOS: readonly ProductionScenario[] = [
  {
    expectationSlug: "initial-hydration",
    input: "initial-hydration",
    transition: "session-switch",
    expectedAction: "auto-apply",
    provenance: REMOTE_PRESENTATION_PROVENANCE.initial,
    owner: "session-history",
    consumer: "session-history-apply",
    runProductionScenario: () =>
      runSettledHistoryScenario({
        visibleMessages: [],
        incomingMessages: initialMessages,
        activeMessageId: null,
        initial: true,
      }),
  },
  {
    expectationSlug: "descendant-append",
    input: "identity-preserving-descendant-append",
    transition: "remote-event-reconciliation",
    expectedAction: "auto-apply",
    provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    owner: "session-history",
    consumer: "session-history-apply",
    runProductionScenario: () =>
      runSettledHistoryScenario({
        visibleMessages: initialMessages,
        incomingMessages: appendedMessages,
        activeMessageId: buildMessageId("child1"),
        initial: false,
        recordedMutation: CHAT_SESSION_CHANGED_MUTATION.SAVED,
      }),
  },
  {
    expectationSlug: "unsafe-context",
    input: "unsafe-context",
    transition: "remote-event-pending",
    expectedAction: "pending",
    provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    owner: "pending-presentation",
    consumer: "pending-presentation-gate",
    runProductionScenario: () =>
      runSettledHistoryScenario({
        visibleMessages: detachedVisibleMessages,
        incomingMessages: detachedIncomingMessages,
        activeMessageId: buildMessageId("selected-assistant"),
        initial: false,
        recordedMutation: CHAT_SESSION_CHANGED_MUTATION.SAVED,
      }),
  },
  {
    expectationSlug: "pending-snapshot",
    input: "pending-snapshot",
    transition: "accepted-apply",
    expectedAction: "explicit-apply",
    provenance: REMOTE_PRESENTATION_PROVENANCE["accepted-apply"],
    owner: "session-lifecycle",
    consumer: "accepted-presentation-apply",
    runProductionScenario: runPendingApplyScenario,
  },
];

const MAPPING_FIELDS = [
  "expectationSlug",
  "input",
  "transition",
  "expectedAction",
  "provenance",
  "owner",
  "consumer",
] as const;
type MappingField = (typeof MAPPING_FIELDS)[number];
type Mapping = Record<MappingField, string>;

const mappingOf = (row: RemotePresentationExpectationCase): Mapping => ({
  expectationSlug: row.expectationSlug,
  input: row.input,
  transition: row.transition,
  expectedAction: row.expectedAction,
  provenance: row.provenance,
  owner: row.owner,
  consumer: row.consumer,
});

const mappingMatchesOracle = (mapping: Mapping, oracle: RemotePresentationExpectationCase): boolean =>
  MAPPING_FIELDS.every((field) => mapping[field] === oracle[field]);

const VALID_VALUES_BY_FIELD: Readonly<Record<MappingField, readonly string[]>> = {
  expectationSlug: REMOTE_PRESENTATION_EXPECTATION_SLUGS,
  input: REMOTE_PRESENTATION_EXPECTATION_INPUT_KINDS,
  transition: REMOTE_PRESENTATION_TRANSITION_KINDS,
  expectedAction: REMOTE_PRESENTATION_EXPECTED_ACTION_KINDS,
  provenance: REMOTE_PRESENTATION_PROVENANCE_KINDS,
  owner: REMOTE_PRESENTATION_OWNER_KINDS,
  consumer: REMOTE_PRESENTATION_EXPECTATION_CONSUMER_KINDS,
};

describe("remote presentation production acceptance bridge", () => {
  it("takes origin provenance values from the generated backend vocabulary", () => {
    expect(REMOTE_PRESENTATION_PROVENANCE["local-proven"]).toBe(PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN);
    expect(REMOTE_PRESENTATION_PROVENANCE.unknown).toBe(PRESENTATION_ORIGIN_KIND.UNKNOWN);
    expect(REMOTE_PRESENTATION_PROVENANCE.initial).toBe(PRESENTATION_ORIGIN_KIND.INITIAL);
  });

  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
    resetLocalActionLedgerForTests();
  });

  it("hands a same-action fallback to real local-proven pending state and explicit Apply: stream-error-retains-partial-for-copy", () => {
    registerLocalAction(sessionId, localActionId, DURABLE_ACTION_KIND.SEND);
    seedSessionRevisionForTest(sessionId, 1);
    const retainedAssistant = {
      ...buildMessage("partial-assistant", "root", "assistant", "received partial"),
      localPartialFailure: { sessionId, actionId: localActionId },
    } satisfies Message;
    const visibleMessages = [initialMessages[0]!, retainedAssistant];
    const settledAction: RuntimeHistoryActionSettlement = {
      action_id: localActionId,
      action_kind: DURABLE_ACTION_KIND.SEND,
      revision: buildSessionRevision(2),
      settlement_generation: trustedSettlementGeneration(2),
      selected_message_id: buildMessageId("child1"),
      terminal_result: { ok: false },
    };
    const historyData = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      initialMessages,
      {
        settlement_generation: trustedSettlementGeneration(2),
        selection: { kind: "selected-leaf", message_id: buildMessageId("child1") },
        action_settlement: settledAction,
      },
    );
    const nextIdentity = createRemotePresentationIdentity(historyData.runtime_history);
    if (nextIdentity === null) throw new Error("Expected settled runtime identity");
    const { result: pendingState } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));
    const lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null> = {
      current: sessionSyncMark(sessionId, identityFor(1, initialMessages), REMOTE_PRESENTATION_PROVENANCE.initial),
    };
    const loadChatHistory = vi.fn();
    let outcome: string | undefined;
    act(() => {
      outcome = applySettledHistory(
        nextIdentity,
        {
          sessionId,
          historyData,
          isLoading: false,
          boundaryKey,
          activeMessageId: buildMessageId("partial-assistant"),
          lastSyncedSessionKeyRef,
          loadChatHistory,
          pendingActiveMessageIdAfterDeleteRef: { current: undefined },
          preservedActiveMessageIdRef: { current: undefined },
          visibleMessages,
          isFollowingRef: { current: true },
          justFinishedAwaitingReconciliationRef: { current: false },
          pendingRemotePresentation: pendingState.current,
          dirtySaveBoundaryKeyRef: { current: null },
          hasMessageEditDraftRef: { current: false },
        },
        {
          reconciliationTriggerReason: "event",
          settledIdentity: nextIdentity,
          episodeGeneration: buildReconciliationEpisodeGeneration(2),
        },
      );
    });
    expect(outcome).toBe("pending");
    expect(pendingState.current.pendingSnapshot).toMatchObject({
      sessionId,
      identity: nextIdentity,
      provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
    });
    expect(loadChatHistory).not.toHaveBeenCalled();
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(1));

    const snapshot = pendingState.current.pendingSnapshot;
    if (!snapshot) throw new Error("Expected the pending owner to admit the snapshot");
    const clearIfConverged = vi.fn();
    expect(
      applyPendingRemotePresentation({
        pendingSnapshot: snapshot,
        currentSessionId: sessionId,
        historyData,
        activeMessageId: buildMessageId("partial-assistant"),
        visibleMessages,
        isFollowing: true,
        isStreaming: false,
        boundaryKey,
        dirtySaveBoundaryKeyRef: { current: null },
        hasMessageEditDraftRef: { current: false },
        justFinishedAwaitingReconciliationRef: { current: false },
        lastAppliedSettlementGenerationRef: { current: null },
        lastSyncedSessionKeyRef,
        crossTabSessionChangeHintsRef: { current: new Map() },
        loadChatHistory,
        clearIfConverged,
      }),
    ).toEqual({ status: "applied" });
    expect(loadChatHistory).toHaveBeenCalledWith(initialMessages, buildMessageId("child1"));
    expect(clearIfConverged).toHaveBeenCalledWith(nextIdentity);
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(2));
  });

  it("connects exactly one production scenario to every independent oracle row", () => {
    expect(PRODUCTION_SCENARIOS.map(({ expectationSlug }) => expectationSlug)).toEqual(
      REMOTE_PRESENTATION_EXPECTATION_CASES.map(({ expectationSlug }) => expectationSlug),
    );
    expect(new Set(PRODUCTION_SCENARIOS.map(({ expectationSlug }) => expectationSlug)).size).toBe(
      REMOTE_PRESENTATION_EXPECTATION_CASES.length,
    );
  });

  it.each(REMOTE_PRESENTATION_EXPECTATION_CASES)(
    "$expectationSlug maps its owner, consumer, provenance, action, and production result",
    (oracle) => {
      const scenario = PRODUCTION_SCENARIOS.find(({ expectationSlug }) => expectationSlug === oracle.expectationSlug);
      if (!scenario) {
        throw new Error(`Missing production scenario for ${oracle.expectationSlug}`);
      }
      expect(mappingOf(scenario)).toEqual(mappingOf(oracle));

      const result = scenario.runProductionScenario();
      expect(result).toEqual({ action: oracle.expectedAction, provenance: oracle.provenance });
    },
  );

  it("keeps a sibling graph pending when a title hint is the last event before the settled response", () => {
    expect(
      runSettledHistoryScenario({
        visibleMessages: initialMessages,
        incomingMessages: siblingMessages,
        activeMessageId: buildMessageId("child1"),
        initial: false,
        recordedMutation: CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED,
      }),
    ).toEqual({
      action: "pending",
      provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    });
  });

  it.each(REMOTE_PRESENTATION_EXPECTATION_CASES)(
    "$expectationSlug rejects every single-field mutation to another valid closed value",
    (oracle) => {
      const scenario = PRODUCTION_SCENARIOS.find(({ expectationSlug }) => expectationSlug === oracle.expectationSlug);
      if (!scenario) {
        throw new Error(`Missing production scenario for ${oracle.expectationSlug}`);
      }
      const mapping = mappingOf(scenario);

      for (const field of MAPPING_FIELDS) {
        const replacement = VALID_VALUES_BY_FIELD[field].find((value) => value !== mapping[field]);
        if (replacement === undefined) {
          throw new Error(`Missing valid mutation value for ${field}`);
        }
        expect(mappingMatchesOracle({ ...mapping, [field]: replacement }, oracle)).toBe(false);
      }
    },
  );
});
