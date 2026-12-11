import type { z } from "zod";
import { normalizeApiError } from "@/hooks/api/apiError";
import type { RuntimeContractVersion, RuntimeTerminalHandoff } from "@/types/api/contracts.gen";
import { RUNTIME_CONTRACT_VERSION, SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import type { RuntimeHistorySettledResponse, RuntimeHistoryUnsettled } from "@/types/api/types.gen";
import { zRuntimeHistorySettledResponse, zRuntimeHistoryUnsettled } from "@/types/api/zod.gen";
import { formatZodIssuesForSafeDetail } from "@/types/errors";
import type { SessionId } from "@/types/semantic-types.gen";
import { notifyRuntimeUpgradeRequired } from "./runtimeReconciliationUpgradeOwner";

export const MAX_RECONCILIATION_ATTEMPTS = 5;
const FIRST_TRANSIENT_DELAY_MS = 100;

export type ReconciliationOutcome =
  | { kind: "settled"; payload: RuntimeHistorySettledResponse }
  | { kind: "terminal-handoff"; handoff: RuntimeTerminalHandoff; cause?: unknown }
  | { kind: "duplicate-upgrade-required"; expected_version: RuntimeContractVersion }
  | { kind: "owner-cancelled"; reason: "stale-generation" | "stopped" };

export type AttemptOutcome = { result: ReconciliationOutcome | null; delayMs: number };

/** One transport attempt: fetch, validate, and classify into the closed adapter-result union. */
export const runReconciliationAttempt = async (input: {
  attempt: number;
  fetch: (sessionId: SessionId, signal?: AbortSignal) => Promise<unknown>;
  signal?: AbortSignal;
  now: () => number;
  previousDelayMs: number;
  sessionId: SessionId;
}): Promise<AttemptOutcome> => {
  try {
    const raw = await input.fetch(input.sessionId, input.signal);
    return handleRuntimeHistoryResponse(raw, input);
  } catch (error) {
    const terminal = classifyTerminalError(error, input.sessionId);
    if (terminal) return { result: attachCause(terminal, error), delayMs: 0 };
    if (input.attempt === MAX_RECONCILIATION_ATTEMPTS) return { result: exhausted(), delayMs: 0 };
    return {
      result: null,
      delayMs: Math.max(input.previousDelayMs, FIRST_TRANSIENT_DELAY_MS * 2 ** (input.attempt - 1)),
    };
  }
};

const handleRuntimeHistoryResponse = (
  raw: unknown,
  input: { attempt: number; now: () => number; previousDelayMs: number },
): AttemptOutcome => {
  const settled = zRuntimeHistorySettledResponse.safeParse(raw);
  if (settled.success) {
    const payload: RuntimeHistorySettledResponse = { ...settled.data };
    return { result: { kind: "settled", payload }, delayMs: 0 };
  }
  const unsettled = zRuntimeHistoryUnsettled.safeParse(raw);
  if (!unsettled.success) {
    return {
      result: validationContractFailure(settled.error.issues, unsettled.error.issues),
      delayMs: 0,
    };
  }
  if (input.attempt === MAX_RECONCILIATION_ATTEMPTS) return { result: exhausted(), delayMs: 0 };
  return { result: null, delayMs: retryDelay(unsettled.data, input.now(), input.previousDelayMs) };
};

const retryDelay = (value: RuntimeHistoryUnsettled, nowMs: number, previousDelayMs: number): number =>
  Math.max(value.minimum_retry_after_ms, Date.parse(value.retry_deadline_utc) - nowMs, previousDelayMs, 0);

const classifyTerminalError = (error: unknown, sessionId: SessionId): ReconciliationOutcome | null => {
  const normalized = normalizeApiError(error);
  if (normalized.kind === "definite-auth") return terminalHandoff({ kind: "auth-required" });
  if (normalized.status === 404) return terminalHandoff({ kind: "session-gone", session_id: sessionId });
  if (normalized.code === SERVER_ERROR_CODE.RUNTIME_CONTRACT_VERSION_MISMATCH) {
    if (notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION)) {
      return terminalHandoff({ kind: "upgrade-required", expected_version: RUNTIME_CONTRACT_VERSION });
    }
    return { kind: "duplicate-upgrade-required", expected_version: RUNTIME_CONTRACT_VERSION };
  }
  return normalized.kind === "unknown" ? contractFailure("runtime-history-request") : null;
};

const terminalHandoff = (handoff: RuntimeTerminalHandoff): ReconciliationOutcome => ({
  kind: "terminal-handoff",
  handoff,
});

const attachCause = (outcome: ReconciliationOutcome, cause: unknown): ReconciliationOutcome =>
  outcome.kind === "terminal-handoff" ? { ...outcome, cause } : outcome;

const contractFailure = (cause: string): ReconciliationOutcome => ({
  kind: "terminal-handoff",
  handoff: { kind: "contract-failure", cause },
});

const validationContractFailure = (
  settledIssues: z.ZodError["issues"],
  unsettledIssues: z.ZodError["issues"],
): ReconciliationOutcome =>
  contractFailure(
    [
      "Runtime history response failed closed validation",
      `settled:\n${formatZodIssuesForSafeDetail(settledIssues)}`,
      `unsettled:\n${formatZodIssuesForSafeDetail(unsettledIssues)}`,
    ].join("\n"),
  );

const exhausted = (): ReconciliationOutcome => ({
  kind: "terminal-handoff",
  handoff: { kind: "transient-exhausted", attempts: MAX_RECONCILIATION_ATTEMPTS },
});
