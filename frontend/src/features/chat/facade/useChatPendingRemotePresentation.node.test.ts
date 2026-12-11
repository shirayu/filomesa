import { describe, expect, it } from "vitest";
import {
  getExpectedSessionRevision,
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import type { ChatBoundaryKey } from "@/types/semantic-types.gen";
import type { RemotePresentationIdentity } from "./remotePresentationContract";
import {
  REMOTE_PRESENTATION_PROVENANCE,
  REMOTE_PRESENTATION_SAFE_CASES,
  REMOTE_PRESENTATION_UNSAFE_CASES,
  REMOTE_PRESENTATION_UNSAFE_REASON_KINDS,
} from "./remotePresentationContract";
import { buildChatHistoryResponse, buildMessage, buildSessionResponse } from "./useChatPageEffects.testUtils";
import { evaluateHistoryForPresentation } from "./useChatPendingRemotePresentation";

const sessionId = buildSessionId("session-1");
const boundaryKey: ChatBoundaryKey = createSessionChatBoundaryKey(sessionId);

const visibleMessages = [
  buildMessage("root", null, "user", "root"),
  buildMessage("child1", "root", "assistant", "assistant reply"),
];
const settledMessages = [
  ...visibleMessages,
  { ...buildMessage("child2", "child1", "user", "follow-up"), created_at: "2026-02-20T00:01:00Z" },
];
const siblingMessages = [
  ...visibleMessages,
  { ...buildMessage("sibling", "root", "assistant", "sibling reply"), created_at: "2026-02-20T00:01:00Z" },
];
const ambiguousSiblingMessages = [
  ...siblingMessages,
  { ...buildMessage("other-sibling", "root", "assistant", "other sibling reply"), created_at: "2026-02-20T00:02:00Z" },
];

const nullDirtySaveBoundaryKeyRef: { current: ChatBoundaryKey | null } = { current: null };

const baseInput = () => ({
  sessionId,
  historyData: buildChatHistoryResponse(
    buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
    settledMessages,
    { settlement_generation: buildSettlementGeneration(3) },
  ),
  identity: {
    session: sessionId,
    revision: buildSessionRevision(2),
    settlementGeneration: buildSettlementGeneration(3),
    selection: { kind: "empty" },
  } satisfies RemotePresentationIdentity,
  activeMessageId: buildMessageId("child1"),
  isFollowing: true,
  isStreaming: false,
  boundaryKey,
  dirtySaveBoundaryKeyRef: nullDirtySaveBoundaryKeyRef,
  hasMessageEditDraft: false,
  justFinishedAwaitingReconciliation: false,
  provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
  visibleMessages,
});

describe("evaluateHistoryForPresentation - safety gate wired to production signals", () => {
  it("applies an identity-preserving descendant append while following", () => {
    const result = evaluateHistoryForPresentation(baseInput());
    expect(result.outcome).toBe("immediate-apply-no-indicator");
    expect(result.pendingSnapshot).toBeNull();
  });

  it("produces a pending snapshot when scroll is not following, even for a descendant append", () => {
    const result = evaluateHistoryForPresentation({ ...baseInput(), isFollowing: false });
    expect(result.outcome).toBe("pending-with-apply-affordance");
    expect(result.pendingSnapshot).toMatchObject({
      sessionId,
      identity: baseInput().identity,
      latestLeafId: buildMessageId("child2"),
      provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
      displayHint: { kind: "generic" },
    });
    expect(result.pendingSnapshot?.debugInfo).toMatchObject({
      outcome: "pending-with-apply-affordance",
      unsafeReasonKinds: [],
      graphShape: "identity-preserving-descendant-append",
      isFollowing: false,
    });
  });

  it("produces a pending snapshot when the active message is not the visible latest leaf", () => {
    const result = evaluateHistoryForPresentation({ ...baseInput(), activeMessageId: buildMessageId("root") });
    expect(result.outcome).toBe("pending-with-apply-affordance");
    expect(result.pendingSnapshot?.latestLeafId).toBe(buildMessageId("child2"));
  });

  it("keeps a sibling branch pending even when the tab is following its visible latest leaf", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      historyData: {
        ...baseInput().historyData,
        runtime_history: { ...baseInput().historyData.runtime_history, messages: siblingMessages },
      },
    });
    expect(result.outcome).toBe("pending-with-apply-affordance");
    expect(result.pendingSnapshot?.latestLeafId).toBe(buildMessageId("sibling"));
    expect(result.pendingSnapshot?.displayHint).toEqual({
      kind: "sibling-added",
      targetMessageId: buildMessageId("child1"),
    });
  });

  it.each([
    [
      "content replacement",
      [
        { ...visibleMessages[0]!, parts: [{ type: "text" as const, text: "changed" }] },
        settledMessages[1]!,
        settledMessages[2]!,
      ],
    ],
    [
      "parent replacement",
      [visibleMessages[0]!, { ...visibleMessages[1]!, parent_chat_message_id: null }, settledMessages[2]!],
    ],
    ["visible deletion", [visibleMessages[0]!]],
  ])("keeps %s pending", (_caseName, messages) => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      historyData: {
        ...baseInput().historyData,
        runtime_history: { ...baseInput().historyData.runtime_history, messages },
      },
    });
    expect(result.outcome).toBe("pending-with-apply-affordance");
    expect(result.pendingSnapshot).not.toBeNull();
    expect(result.pendingSnapshot?.displayHint).toEqual({ kind: "generic" });
  });

  it("falls back to a generic hint when more than one new sibling branch is present", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      historyData: {
        ...baseInput().historyData,
        runtime_history: { ...baseInput().historyData.runtime_history, messages: ambiguousSiblingMessages },
      },
    });

    expect(result.outcome).toBe("pending-with-apply-affordance");
    expect(result.pendingSnapshot?.displayHint).toEqual({ kind: "generic" });
  });

  it("keeps a descendant append pending when scroll is not following", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      isFollowing: false,
    });
    expect(result.outcome).toBe("pending-with-apply-affordance");
  });

  it("still treats an in-flight stream as unsafe for a descendant append", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      isStreaming: true,
    });
    expect(result.outcome).toBe("unsafe-non-effect-pending");
    expect(result.pendingSnapshot).not.toBeNull();
  });

  it("applies initial hydration when the tab has never rendered a message", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      activeMessageId: null,
      visibleMessages: [],
    });
    expect(result.outcome).toBe("immediate-apply-no-indicator");
    expect(result.pendingSnapshot).toBeNull();
  });

  it("still produces a pending snapshot when activeMessageId is null on a non-empty visible tree (e.g. after a root-branch deletion)", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      activeMessageId: null,
      visibleMessages,
    });
    expect(result.outcome).toBe("pending-with-apply-affordance");
    expect(result.pendingSnapshot?.latestLeafId).toBe(buildMessageId("child2"));
  });

  it("fails closed when the caller cannot prove whether the visible tree is empty", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      activeMessageId: null,
      visibleMessages: undefined,
    });
    expect(result.outcome).toBe("pending-with-apply-affordance");
    expect(result.pendingSnapshot).not.toBeNull();
  });

  it("still treats an in-flight stream as unsafe for a tab with no visible content", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      activeMessageId: null,
      visibleMessages: [],
      isStreaming: true,
    });
    expect(result.outcome).toBe("unsafe-non-effect-pending");
    expect(result.pendingSnapshot).not.toBeNull();
  });

  it("still produces a pending snapshot for a tab with no visible content when scroll is not following", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      activeMessageId: null,
      visibleMessages: [],
      isFollowing: false,
    });
    expect(result.outcome).toBe("pending-with-apply-affordance");
  });

  it("treats an in-flight stream as unsafe regardless of graph/scroll and still produces a pending snapshot", () => {
    const result = evaluateHistoryForPresentation({ ...baseInput(), isStreaming: true });
    expect(result.outcome).toBe("unsafe-non-effect-pending");
    expect(result.pendingSnapshot).not.toBeNull();
  });

  it("treats an in-flight persisted mutation as unsafe", async () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    const mutation = runPersistedSessionMutation(sessionId, async () => {
      const result = evaluateHistoryForPresentation(baseInput());
      expect(result.outcome).toBe("unsafe-non-effect-pending");
      return { ok: true };
    });
    await mutation;
  });

  it("treats a dirty save boundary match as unsafe", () => {
    const result = evaluateHistoryForPresentation({
      ...baseInput(),
      dirtySaveBoundaryKeyRef: { current: boundaryKey },
    });
    expect(result.outcome).toBe("unsafe-non-effect-pending");
  });

  it("treats an inline message edit draft as unsafe", () => {
    const result = evaluateHistoryForPresentation({ ...baseInput(), hasMessageEditDraft: true });
    expect(result.outcome).toBe("unsafe-non-effect-pending");
  });

  it("treats just-finished-awaiting-reconciliation as unsafe", () => {
    const result = evaluateHistoryForPresentation({ ...baseInput(), justFinishedAwaitingReconciliation: true });
    expect(result.outcome).toBe("unsafe-non-effect-pending");
  });

  it("fails closed when a presentation provenance is missing or not pending-capable", () => {
    const missing = evaluateHistoryForPresentation({
      ...baseInput(),
      provenance: undefined,
    });
    expect(missing.outcome).toBe("unsafe-non-effect-pending");
    expect(missing.pendingSnapshot).toBeNull();

    const local = evaluateHistoryForPresentation({
      ...baseInput(),
      provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
      forcePending: true,
    });
    expect(local.outcome).toBe("pending-with-apply-affordance");
    expect(local.pendingSnapshot?.provenance).toBe(REMOTE_PRESENTATION_PROVENANCE["local-proven"]);
  });

  it("wires every unsafe reason kind to a production input with zero set difference", () => {
    const wiredUnsafeInputs: Record<
      (typeof REMOTE_PRESENTATION_UNSAFE_REASON_KINDS)[number],
      () => ReturnType<typeof baseInput>
    > = {
      "in-flight-stream": () => ({ ...baseInput(), isStreaming: true }),
      "in-flight-persisted-mutation": () => baseInput(),
      "dirty-optimistic": () => ({ ...baseInput(), dirtySaveBoundaryKeyRef: { current: boundaryKey } }),
      "message-edit-draft": () => ({ ...baseInput(), hasMessageEditDraft: true }),
      "just-finished-awaiting-reconciliation": () => ({ ...baseInput(), justFinishedAwaitingReconciliation: true }),
    };
    expect(new Set(Object.keys(wiredUnsafeInputs))).toEqual(new Set(REMOTE_PRESENTATION_UNSAFE_REASON_KINDS));

    expect(evaluateHistoryForPresentation(wiredUnsafeInputs["in-flight-stream"]()).outcome).toBe(
      "unsafe-non-effect-pending",
    );
    expect(evaluateHistoryForPresentation(wiredUnsafeInputs["dirty-optimistic"]()).outcome).toBe(
      "unsafe-non-effect-pending",
    );
    expect(evaluateHistoryForPresentation(wiredUnsafeInputs["message-edit-draft"]()).outcome).toBe(
      "unsafe-non-effect-pending",
    );
    expect(evaluateHistoryForPresentation(wiredUnsafeInputs["just-finished-awaiting-reconciliation"]()).outcome).toBe(
      "unsafe-non-effect-pending",
    );
  });
});

describe("indicator/pending transition matrix (contract.indicator-pending-transition)", () => {
  // The indicator's only source of truth is the settled-snapshot comparison, and
  // pending/apply-affordance state follows the contract transitions with revision non-effect
  // until an explicit apply.
  it.each(REMOTE_PRESENTATION_SAFE_CASES)(
    "safe case $caseSlug: outcome and revision non-effect match the fixture row",
    ({ graphShape, scrollFollowing, outcome }) => {
      resetChatSaveCoordinatorForTest();
      seedSessionRevisionForTest(sessionId, 1);
      const graphInput =
        graphShape === "initial-hydration"
          ? { visibleMessages: [], activeMessageId: null }
          : graphShape === "identity-preserving-descendant-append"
            ? { visibleMessages, activeMessageId: buildMessageId("child1") }
            : {
                visibleMessages,
                activeMessageId: buildMessageId("child1"),
                historyData: {
                  ...baseInput().historyData,
                  runtime_history: { ...baseInput().historyData.runtime_history, messages: siblingMessages },
                },
              };
      const result = evaluateHistoryForPresentation({
        ...baseInput(),
        ...graphInput,
        isFollowing: scrollFollowing,
      });

      expect(result.outcome).toBe(outcome);
      expect(result.pendingSnapshot === null).toBe(outcome === "immediate-apply-no-indicator");
      // Producing (or not producing) a pending snapshot never itself commits a revision; only an
      // explicit apply does.
      expect(getExpectedSessionRevision(sessionId)).toBe(1);
    },
  );

  const unsafeOverrides: Record<
    (typeof REMOTE_PRESENTATION_UNSAFE_REASON_KINDS)[number],
    Partial<ReturnType<typeof baseInput>>
  > = {
    "in-flight-stream": { isStreaming: true },
    "in-flight-persisted-mutation": {},
    "dirty-optimistic": { dirtySaveBoundaryKeyRef: { current: boundaryKey } },
    "message-edit-draft": { hasMessageEditDraft: true },
    "just-finished-awaiting-reconciliation": { justFinishedAwaitingReconciliation: true },
  };

  it.each(REMOTE_PRESENTATION_UNSAFE_CASES.filter((row) => row.unsafeReasonKind !== "in-flight-persisted-mutation"))(
    "unsafe case $caseSlug: forces pending with revision non-effect regardless of graph/scroll",
    ({ unsafeReasonKind, outcome }) => {
      resetChatSaveCoordinatorForTest();
      seedSessionRevisionForTest(sessionId, 1);
      const result = evaluateHistoryForPresentation({ ...baseInput(), ...unsafeOverrides[unsafeReasonKind] });

      expect(result.outcome).toBe(outcome);
      expect(result.pendingSnapshot).not.toBeNull();
      expect(getExpectedSessionRevision(sessionId)).toBe(1);
    },
  );

  it("unsafe case 'unsafe.in-flight-persisted-mutation': forces pending with revision non-effect while a mutation is in flight", async () => {
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(sessionId, 1);
    const unsafeCase = REMOTE_PRESENTATION_UNSAFE_CASES.find(
      (row) => row.unsafeReasonKind === "in-flight-persisted-mutation",
    );
    if (!unsafeCase) {
      throw new Error("expected an in-flight-persisted-mutation fixture row");
    }
    const mutation = runPersistedSessionMutation(sessionId, async () => {
      const result = evaluateHistoryForPresentation(baseInput());
      expect(result.outcome).toBe(unsafeCase.outcome);
      expect(result.pendingSnapshot).not.toBeNull();
      return { ok: true };
    });
    await mutation;
    expect(getExpectedSessionRevision(sessionId)).toBe(1);
  });
});
