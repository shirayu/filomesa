import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { QueryClient, UseMutationResult } from "@tanstack/react-query";
import { screen } from "@testing-library/react";
import { expect, vi } from "vitest";
import { z } from "zod";
import { CACHE_KEYS } from "@/constants/cache";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { triggerChatHistoryReconciliation } from "./chatHistoryReconciliationTrigger";
import { getExpectedSessionRevision, seedSessionRevisionForTest } from "./chatSaveCoordinator";

export const sessionOne = buildSessionId("session-1");
export const sessionTwo = buildSessionId("session-2");
export type SessionId = typeof sessionOne;
export type DeleteMutationResult = UseMutationResult<unknown, Error, SessionId>;
export type GenericSpy = ReturnType<typeof vi.spyOn<object, never>>;

export const createSession = (id: SessionId, title: string): ChatSessionResponse => ({
  id,
  user_id: buildUserId("user-1"),
  title,
  created_at: "2024-01-01T00:00:00.000Z",
  last_activity: "2024-01-01T00:00:00.000Z",
  revision: trustedSessionRevision(1),
});

export const createSessionsResult = () => ({
  sessions: [createSession(sessionOne, "Session One"), createSession(sessionTwo, "Session Two")],
  isLoading: false,
  fetchNextPage: vi.fn(),
  hasNextPage: false,
  isFetchingNextPage: false,
});

export const createSuccessfulDeleteMutation = (queryClient: QueryClient): DeleteMutationResult["mutate"] =>
  vi.fn((targetSession, options) => {
    options?.onSuccess?.(undefined, targetSession, undefined, { client: queryClient, meta: undefined });
  });

const effectReceiptRowSchema = z.object({
  row_id: z.string(),
  caller_sequence_id: z.string(),
  required_command_port: z.string(),
  session_identity_provenance: z.string(),
  reason_provenance: z.string(),
  surface_results: z.record(z.string(), z.literal("effect")),
  duplicate_result: z.literal("non-effect"),
  other_session_result: z.literal("non-effect"),
});
const failureReceiptRowSchema = z.object({
  row_id: z.string(),
  caller_sequence_id: z.string(),
  required_command_port: z.string(),
  command_result: z.literal("not-invoked"),
  non_effect_surfaces: z.record(z.string(), z.literal("non-effect")),
});
const behaviorReceiptSchema = z.object({
  inventory_id: z.string(),
  closed_reason: z.literal("session-gone"),
  command_port: z.literal("createSessionDepartureCommand"),
  rows: z.array(effectReceiptRowSchema),
  failure_rows: z.array(failureReceiptRowSchema),
});
const inventorySchema = z.object({
  inventory_id: z.string(),
  closed_reason: z.literal("session-gone"),
  rows: z.array(
    z.object({
      row_id: z.string(),
      required_command_port: z.literal("createSessionDepartureCommand"),
      side_effect_surfaces: z.array(z.string()),
      duplicate_non_effect: z.literal(true),
      other_session_non_effect: z.literal(true),
    }),
  ),
  failure_rows: z.array(z.object({ row_id: z.string(), non_effect_surfaces: z.array(z.string()) })),
});

const readJson = (path: string): unknown => JSON.parse(readFileSync(resolve(process.cwd(), path), "utf-8"));
export const behaviorReceipt = behaviorReceiptSchema.parse(
  readJson("tests/fixtures/cross_tab_event/deletion-caller-behavior-receipt.json"),
);
export const callerInventory = inventorySchema.parse(
  readJson("tests/fixtures/cross_tab_event/deletion-caller-inventory.json"),
);
export const observedCallerSequenceKeys = new Set<string>();

export const consumeEffectReceipt = (callerSequenceKey: string) => {
  const receiptRow = behaviorReceipt.rows.find((row) => row.caller_sequence_id === callerSequenceKey);
  expect(receiptRow, `missing behavior receipt row for ${callerSequenceKey}`).toBeDefined();
  const inventoryRow = callerInventory.rows.find((row) => row.row_id === receiptRow?.row_id);
  expect(inventoryRow, `missing inventory row for ${callerSequenceKey}`).toBeDefined();
  expect(receiptRow?.required_command_port).toBe(
    callerInventory.rows.find((row) => row.row_id === receiptRow?.row_id)?.required_command_port,
  );
  expect(Object.keys(receiptRow?.surface_results ?? {}).sort()).toEqual(
    [...(inventoryRow?.side_effect_surfaces ?? [])].sort(),
  );
  expect(receiptRow?.session_identity_provenance).not.toHaveLength(0);
  expect(receiptRow?.reason_provenance).toContain("session-gone");
  observedCallerSequenceKeys.add(callerSequenceKey);
};

export const consumeFailureReceipt = (callerSequenceKey: string) => {
  const receiptRow = behaviorReceipt.failure_rows.find((row) => row.caller_sequence_id === callerSequenceKey);
  expect(receiptRow, `missing failure receipt row for ${callerSequenceKey}`).toBeDefined();
  const inventoryRow = callerInventory.failure_rows.find((row) => row.row_id === receiptRow?.row_id);
  expect(inventoryRow, `missing failure inventory row for ${callerSequenceKey}`).toBeDefined();
  expect(receiptRow?.command_result).toBe("not-invoked");
  expect(Object.keys(receiptRow?.non_effect_surfaces ?? {}).sort()).toEqual(
    [...(inventoryRow?.non_effect_surfaces ?? [])].sort(),
  );
  observedCallerSequenceKeys.add(callerSequenceKey);
};

export const seedDepartureSurfaces = async (queryClient: QueryClient, sessionId: SessionId) => {
  seedSessionRevisionForTest(sessionId, 3);
  await triggerChatHistoryReconciliation(queryClient, sessionId, "event", {
    onPersistedActionOutcome: () => undefined,
  });
};

export const seedAllDepartureSurfaces = async (queryClient: QueryClient) => {
  await seedDepartureSurfaces(queryClient, sessionOne);
  await seedDepartureSurfaces(queryClient, sessionTwo);
};

export const expectDepartureEffects = (
  queryClient: QueryClient,
  sessionId: SessionId,
  active: boolean,
  reconciliationCancellationCalls: readonly string[],
) => {
  const otherSessionId = sessionId === sessionOne ? sessionTwo : sessionOne;
  expect(queryClient.removeQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) });
  expect(queryClient.removeQueries).toHaveBeenCalledWith({
    queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId),
  });
  expect(queryClient.removeQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_SESSION_META(sessionId) });
  expect(queryClient.removeQueries).not.toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_HISTORY(otherSessionId) });
  expect(queryClient.removeQueries).not.toHaveBeenCalledWith({
    queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(otherSessionId),
  });
  expect(queryClient.removeQueries).not.toHaveBeenCalledWith({
    queryKey: CACHE_KEYS.CHAT_SESSION_META(otherSessionId),
  });
  expect(() => getExpectedSessionRevision(sessionId)).toThrow();
  expect(getExpectedSessionRevision(otherSessionId)).toBeDefined();
  expect(reconciliationCancellationCalls).toContain(sessionId);
  expect(reconciliationCancellationCalls).not.toContain(otherSessionId);
  if (active) {
    expect(screen.getByTestId("current-session")).toHaveTextContent("none");
    expect(screen.getByTestId("location")).toHaveTextContent("/chat");
  } else {
    expect(screen.getByTestId("current-session")).toHaveTextContent(sessionOne);
    expect(screen.getByTestId("location")).toHaveTextContent(`/chat/${sessionOne}`);
  }
};

export const expectDepartureCommand = (
  departureCalls: readonly { sessionId: string; reason: string }[],
  sessionId: SessionId,
) => {
  expect(departureCalls).toContainEqual({ sessionId, reason: "session-gone" });
};

const hasRemovedQuery = (removeQueries: GenericSpy, queryKey: readonly unknown[]) =>
  removeQueries.mock.calls.some(([filters]: [unknown, ...unknown[]]) => {
    if (typeof filters !== "object" || filters === null || !("queryKey" in filters)) return false;
    return JSON.stringify(filters.queryKey) === JSON.stringify(queryKey);
  });

const hasExpectedSessionRevision = (sessionId: SessionId): boolean => {
  try {
    getExpectedSessionRevision(sessionId);
    return true;
  } catch {
    return false;
  }
};

type EffectResult = "effect" | "non-effect";

export const observeEffectReceipt = (
  callerSequenceKey: string,
  removeQueries: GenericSpy,
  sessionId: SessionId,
  active: boolean,
  duplicateResult: EffectResult,
  otherSessionResult: EffectResult,
  reconciliationCancellationCalls: readonly string[],
) => {
  const receiptRow = behaviorReceipt.rows.find((row) => row.caller_sequence_id === callerSequenceKey);
  const inventoryRow = callerInventory.rows.find((row) => row.row_id === receiptRow?.row_id);
  expect(receiptRow).toBeDefined();
  expect(inventoryRow).toBeDefined();
  const otherSessionId = sessionId === sessionOne ? sessionTwo : sessionOne;
  const observedSurfaceResults: Record<string, EffectResult> = Object.fromEntries(
    (inventoryRow?.side_effect_surfaces ?? []).map((surface) => {
      const effect =
        (surface === "chat-history-cache" && hasRemovedQuery(removeQueries, CACHE_KEYS.CHAT_HISTORY(sessionId))) ||
        (surface === "workflow-history-cache" &&
          hasRemovedQuery(removeQueries, CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId))) ||
        (surface === "session-meta-cache" && hasRemovedQuery(removeQueries, CACHE_KEYS.CHAT_SESSION_META(sessionId))) ||
        (surface === "session-revision" && !hasExpectedSessionRevision(sessionId)) ||
        (surface === "reconciliation-episode" && reconciliationCancellationCalls.includes(sessionId)) ||
        (surface === "chat-state" && active && screen.getByTestId("current-session").textContent === "none") ||
        (surface === "current-session" && active && screen.getByTestId("current-session").textContent === "none") ||
        (surface === "navigation" && active && screen.getByTestId("location").textContent === "/chat");
      return [surface, effect ? "effect" : "non-effect"];
    }),
  );
  const otherSessionUnchanged =
    !hasRemovedQuery(removeQueries, CACHE_KEYS.CHAT_HISTORY(otherSessionId)) &&
    !hasRemovedQuery(removeQueries, CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(otherSessionId)) &&
    !hasRemovedQuery(removeQueries, CACHE_KEYS.CHAT_SESSION_META(otherSessionId)) &&
    hasExpectedSessionRevision(otherSessionId) &&
    !reconciliationCancellationCalls.includes(otherSessionId);

  expect(receiptRow?.surface_results).toEqual(observedSurfaceResults);
  expect(receiptRow?.duplicate_result).toBe(duplicateResult);
  expect(receiptRow?.other_session_result).toBe(otherSessionUnchanged ? "non-effect" : otherSessionResult);
  expect(Object.values(observedSurfaceResults).every((result) => result === "effect")).toBe(true);
  expect(otherSessionUnchanged).toBe(otherSessionResult === "non-effect");
};

export const observeFailureReceipt = (
  removeQueries: GenericSpy,
  sessionId: SessionId,
  reconciliationCancellationCalls: readonly string[],
) => {
  const receiptRow = behaviorReceipt.failure_rows.find(
    (row) => row.caller_sequence_id === "production.local-delete.failed",
  );
  const inventoryRow = callerInventory.failure_rows.find((row) => row.row_id === receiptRow?.row_id);
  const observedNonEffectSurfaces: Record<string, EffectResult> = Object.fromEntries(
    (inventoryRow?.non_effect_surfaces ?? []).map((surface) => {
      const unchanged =
        (surface === "chat-history-cache" && !hasRemovedQuery(removeQueries, CACHE_KEYS.CHAT_HISTORY(sessionId))) ||
        (surface === "workflow-history-cache" &&
          !hasRemovedQuery(removeQueries, CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId))) ||
        (surface === "session-meta-cache" &&
          !hasRemovedQuery(removeQueries, CACHE_KEYS.CHAT_SESSION_META(sessionId))) ||
        (surface === "session-revision" && hasExpectedSessionRevision(sessionId)) ||
        (surface === "reconciliation-episode" && !reconciliationCancellationCalls.includes(sessionId)) ||
        (surface === "chat-state" && screen.getByTestId("current-session").textContent === sessionId) ||
        (surface === "current-session" && screen.getByTestId("current-session").textContent === sessionId) ||
        (surface === "navigation" && screen.getByTestId("location").textContent === `/chat/${sessionId}`);
      return [surface, unchanged ? "non-effect" : "effect"];
    }),
  );
  expect(receiptRow?.command_result).toBe("not-invoked");
  expect(receiptRow?.non_effect_surfaces).toEqual(observedNonEffectSurfaces);
  expect(Object.values(observedNonEffectSurfaces).every((result) => result === "non-effect")).toBe(true);
  expect(getExpectedSessionRevision(sessionTwo)).toBeDefined();
};
