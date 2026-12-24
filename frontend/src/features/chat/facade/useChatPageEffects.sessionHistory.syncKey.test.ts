import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { resetChatSaveCoordinatorForTest } from "@/features/chat/sessions/chatSaveCoordinator";
import {
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import {
  compareAcceptedRemotePresentationIdentity,
  REMOTE_PRESENTATION_PROVENANCE,
  type RemotePresentationIdentity,
} from "./remotePresentationContract";
import { useChatPageEffects } from "./useChatPageEffects";
import { type SessionHistorySyncMark, syncSessionHistoryState } from "./useChatPageEffects.sessionHistory";
import {
  buildChatHistoryResponse,
  buildMessage,
  createParams,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

const settledSnapshotIdentityInventory = z
  .object({
    identity_fields: z.array(z.string()).length(4),
    forbidden_key_inputs: z.array(z.string()).min(1),
    literal_identity_rows: z.array(
      z.object({
        row_id: z.string().min(1),
        session_literal: z.uuid(),
        revision: z.int().gte(1),
        settlement_generation: z.int().gte(1),
        selection_kind: z.enum(["empty", "selected-leaf"]),
        selected_message_literal: z.uuid().nullable(),
      }),
    ),
    identity_contrast_rows: z.array(
      z.object({
        row_id: z.string().min(1),
        session_changes: z.boolean(),
        revision_changes: z.boolean(),
        settlement_generation_changes: z.boolean(),
        settlement_generation_direction: z.enum(["newer", "older", "same"]),
        selection_changes: z.boolean(),
        expected_outcome: z.enum(["apply-required", "non-effect", "contract-failure"]),
      }),
    ),
  })
  .parse(
    JSON.parse(
      readFileSync(
        resolve(process.cwd(), "tests/fixtures/cross_tab_event/settled-snapshot-identity-inventory.json"),
        "utf8",
      ),
    ),
  );

type IdentityContrastRow = (typeof settledSnapshotIdentityInventory.identity_contrast_rows)[number];

const CONTRAST_SESSION_LITERAL = settledSnapshotIdentityInventory.literal_identity_rows[0].session_literal;
const CONTRAST_CHANGED_SESSION_LITERAL = "00000000-0000-4000-8000-000000000099";
const CONTRAST_GENERATIONS = { newer: 3, older: 1, same: 2 } as const;

const createContrastFixture = (row: IdentityContrastRow) => {
  const sessionId = buildSessionId(CONTRAST_SESSION_LITERAL);
  const nextSessionId = buildSessionId(
    row.session_changes ? CONTRAST_CHANGED_SESSION_LITERAL : CONTRAST_SESSION_LITERAL,
  );
  const initialMessages = [buildMessage("root", null, "user", "initial")];
  const nextMessages = [buildMessage("root", null, "user", row.selection_changes ? "changed" : "same")];
  const nextSelection = row.selection_changes
    ? { kind: "selected-leaf" as const, message_id: nextMessages[0]!.id! }
    : { kind: "empty" as const };
  const initialGeneration = 2;
  const nextGeneration = CONTRAST_GENERATIONS[row.settlement_generation_direction];
  const initialHistory = buildChatHistoryResponse(
    { id: sessionId, revision: buildSessionRevision(1) },
    initialMessages,
    { settlement_generation: buildSettlementGeneration(initialGeneration), selection: { kind: "empty" } },
  );
  const nextHistory = buildChatHistoryResponse(
    { id: nextSessionId, revision: buildSessionRevision(row.revision_changes ? 2 : 1) },
    nextMessages,
    { settlement_generation: buildSettlementGeneration(nextGeneration), selection: nextSelection },
  );
  const baseIdentity: RemotePresentationIdentity = {
    session: sessionId,
    revision: buildSessionRevision(1),
    settlementGeneration: buildSettlementGeneration(2),
    selection: { kind: "empty" },
  };
  const candidateIdentity: RemotePresentationIdentity = {
    session: nextSessionId,
    revision: buildSessionRevision(row.revision_changes ? 2 : 1),
    settlementGeneration: buildSettlementGeneration(nextGeneration),
    selection: nextSelection,
  };
  return { sessionId, initialHistory, nextHistory, baseIdentity, candidateIdentity };
};

describe("session history settled snapshot identity", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    resetChatSaveCoordinatorForTest();
  });

  afterEach(() => {
    teardownDomEffectTestEnv();
  });

  it.each(settledSnapshotIdentityInventory.literal_identity_rows)("uses the inventory identity for $row_id", (row) => {
    const sessionId = buildSessionId(row.session_literal);
    const historyLoadFrameRef: { current: number | null } = { current: null };
    const lastSyncedSessionKeyRef: { current: SessionHistorySyncMark | null } = { current: null };
    const loadChatHistory = vi.fn();
    const selectedMessageId =
      row.selected_message_literal === null ? null : buildMessageId(row.selected_message_literal);
    const rootMessage = buildMessage("root", null, "user", "same messages");
    const identityMessage = selectedMessageId === null ? rootMessage : { ...rootMessage, id: selectedMessageId };

    syncSessionHistoryState({
      sessionId,
      isTempMode: false,
      isLoading: false,
      historyData: buildChatHistoryResponse(
        { id: sessionId, revision: buildSessionRevision(row.revision) },
        [identityMessage],
        {
          settlement_generation: buildSettlementGeneration(row.settlement_generation),
          selection:
            row.selection_kind === "empty"
              ? { kind: "empty" }
              : { kind: "selected-leaf", message_id: identityMessage.id! },
        },
      ),
      clearChat: vi.fn(),
      setCurrentSessionId: vi.fn(),
      loadChatHistory,
      pendingActiveMessageIdAfterDeleteRef: { current: undefined },
      preservedActiveMessageIdRef: { current: undefined },
      historyLoadFrameRef,
      lastSyncedSessionKeyRef,
    });

    vi.advanceTimersByTime(20);

    expect(lastSyncedSessionKeyRef.current).toEqual({
      kind: "session",
      sessionId,
      identity: {
        session: sessionId,
        revision: buildSessionRevision(row.revision),
        settlementGeneration: buildSettlementGeneration(row.settlement_generation),
        selection:
          row.selection_kind === "empty"
            ? { kind: "empty" }
            : { kind: "selected-leaf", message_id: identityMessage.id },
      },
      provenance: REMOTE_PRESENTATION_PROVENANCE.initial,
    });
  });

  it.each(settledSnapshotIdentityInventory.identity_contrast_rows)("proves the inventory contrast $row_id", (row) => {
    const fixture = createContrastFixture(row);
    const historyLoadFrameRef: { current: number | null } = { current: null };
    const lastSyncedSessionKeyRef: { current: SessionHistorySyncMark | null } = { current: null };
    const loadChatHistory = vi.fn();
    const baseParams = {
      sessionId: fixture.sessionId,
      isTempMode: false,
      isLoading: false,
      clearChat: vi.fn(),
      setCurrentSessionId: vi.fn(),
      loadChatHistory,
      pendingActiveMessageIdAfterDeleteRef: { current: undefined },
      preservedActiveMessageIdRef: { current: undefined },
      historyLoadFrameRef,
      lastSyncedSessionKeyRef,
    };

    const identityOutcome = compareAcceptedRemotePresentationIdentity(fixture.candidateIdentity, fixture.baseIdentity);
    if (row.expected_outcome === "apply-required") {
      expect(identityOutcome).toBe("newer");
    } else if (row.expected_outcome === "contract-failure") {
      expect(identityOutcome).toBe("contract-conflict");
    } else {
      expect(["accepted", "older", "identity-mismatch"]).toContain(identityOutcome);
    }

    syncSessionHistoryState({ ...baseParams, historyData: fixture.initialHistory });
    vi.advanceTimersByTime(20);
    syncSessionHistoryState({ ...baseParams, historyData: fixture.nextHistory });
    vi.advanceTimersByTime(20);

    expect(loadChatHistory).toHaveBeenCalledTimes(row.expected_outcome === "apply-required" ? 2 : 1);
  });

  it("proves the revision contrasts through the production page-effects caller", () => {
    const sessionId = buildSessionId(settledSnapshotIdentityInventory.literal_identity_rows[0].session_literal);
    const initialMessages = [buildMessage("root", null, "user", "initial")];
    const changedMessages = [buildMessage("root", null, "user", "changed")];
    const params = createParams({
      sessionId,
      currentSessionId: sessionId,
      isLoading: false,
      historyData: buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(1) }, initialMessages),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledTimes(1);
    vi.mocked(params.loadChatHistory).mockClear();

    rerender({
      ...params,
      historyData: buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(1) }, changedMessages),
    });
    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).not.toHaveBeenCalled();

    rerender({
      ...params,
      historyData: buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(2) }, initialMessages),
    });
    vi.advanceTimersByTime(20);
    expect(params.loadChatHistory).toHaveBeenCalledTimes(1);
  });

  it("does not apply a history snapshot that omits the required revision", () => {
    const sessionId = buildSessionId("session-sync-key-oracle");
    const historyLoadFrameRef: { current: number | null } = { current: null };
    const lastSyncedSessionKeyRef: { current: SessionHistorySyncMark | null } = { current: null };
    const loadChatHistory = vi.fn();
    const historyData = buildChatHistoryResponse({ id: sessionId }, [
      buildMessage("root", null, "user", "missing revision"),
    ]);
    Reflect.deleteProperty(historyData.runtime_history, "revision");

    syncSessionHistoryState({
      sessionId,
      isTempMode: false,
      isLoading: false,
      historyData,
      clearChat: vi.fn(),
      setCurrentSessionId: vi.fn(),
      loadChatHistory,
      pendingActiveMessageIdAfterDeleteRef: { current: undefined },
      preservedActiveMessageIdRef: { current: undefined },
      historyLoadFrameRef,
      lastSyncedSessionKeyRef,
    });
    vi.advanceTimersByTime(20);

    expect(loadChatHistory).not.toHaveBeenCalled();
    expect(lastSyncedSessionKeyRef.current).toBeNull();
  });
});
