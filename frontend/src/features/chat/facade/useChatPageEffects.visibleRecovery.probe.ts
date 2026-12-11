import {
  closeSessionMutationGate,
  getExpectedSessionRevision,
  waitForSessionMutationGateCloseEffects,
} from "@/features/chat/sessions/chatSaveCoordinator";
import type { LocalStreamLifecycleSnapshot } from "@/features/chat/sessions/localStreamLifecycle";
import { compareRuntimeHistoryProbe } from "@/features/chat/sessions/runtimeHistoryProbeComparison";
import { notifyRuntimeUpgradeRequired } from "@/features/chat/sessions/runtimeReconciliationUpgradeOwner";
import { normalizeApiError } from "@/hooks/api/apiError";
import { isSessionGoneError } from "@/hooks/api/sessionReadError";
import type { AuthRecoveryService } from "@/hooks/auth/authRecoveryService";
import { RUNTIME_CONTRACT_VERSION, SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import type {
  DurationMilliseconds,
  SessionId,
  SessionRevision,
  SettlementGeneration,
} from "@/types/semantic-types.gen";
import { trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import { logRuntimeHistoryProbeDecision } from "./useChatPageEffects.visibleRecovery.logging";

const PROBE_BASE_INTERVAL_MS = 10_000;
const PROBE_JITTER_MS = 2_000;
export const PROBE_TIMEOUT_MS: DurationMilliseconds = trustedDurationMilliseconds(3_000);
export const PROBE_CANCELLED = Symbol("probe-cancelled");
export const PROBE_TIMED_OUT = Symbol("probe-timed-out");

type ProbeWorkOutcome = { kind: "value"; value: unknown } | { kind: "error"; error: unknown };
export type ProbeOutcome = ProbeWorkOutcome | typeof PROBE_CANCELLED | typeof PROBE_TIMED_OUT;

export const nextProbeInterval = (): number =>
  PROBE_BASE_INTERVAL_MS + Math.floor(Math.random() * (PROBE_JITTER_MS + 1));

const handoffProbeError = (
  error: unknown,
  sessionId: SessionId,
  authRecoveryService: AuthRecoveryService,
  departureCommand?: (sessionId: SessionId, reason: "session-gone") => void,
) => {
  const normalized = normalizeApiError(error);
  if (isSessionGoneError(error)) {
    departureCommand?.(sessionId, "session-gone");
  } else if (normalized.kind === "definite-auth") {
    if (authRecoveryService.getAuthRequiredSnapshot() === null) authRecoveryService.requireAuth(error);
  } else if (normalized.code === SERVER_ERROR_CODE.RUNTIME_CONTRACT_VERSION_MISMATCH) {
    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);
  }
};

interface SettleVisibleProbeParams {
  outcome: ProbeOutcome;
  generation: number;
  currentGeneration: number;
  probeSnapshot: LocalStreamLifecycleSnapshot;
  sessionId: SessionId;
  authRecoveryService: AuthRecoveryService;
  departureCommand?: (sessionId: SessionId, reason: "session-gone") => void;
  lastAppliedSettlementGenerationRef?: React.RefObject<SettlementGeneration | null>;
  onLocalUnsettledProbe: (generation: number, snapshot: LocalStreamLifecycleSnapshot) => boolean;
  onFinish: (generation: number) => void;
}

export const settleVisibleHistoryProbe = async ({
  outcome,
  generation,
  currentGeneration,
  probeSnapshot,
  sessionId,
  authRecoveryService,
  departureCommand,
  lastAppliedSettlementGenerationRef,
  onLocalUnsettledProbe,
  onFinish,
}: SettleVisibleProbeParams): Promise<void> => {
  if (generation !== currentGeneration || outcome === PROBE_CANCELLED || outcome === PROBE_TIMED_OUT) {
    onFinish(generation);
    return;
  }
  if (outcome.kind === "error") {
    handoffProbeError(outcome.error, sessionId, authRecoveryService, departureCommand);
    onFinish(generation);
    return;
  }

  let revision: SessionRevision | null = null;
  try {
    revision = getExpectedSessionRevision(sessionId);
  } catch {}
  const decision = compareRuntimeHistoryProbe(outcome.value, {
    revision,
    settlementGeneration: lastAppliedSettlementGenerationRef?.current ?? null,
  });
  logRuntimeHistoryProbeDecision(decision);
  if (decision.kind !== "reconcile") {
    onFinish(generation);
    return;
  }
  if (decision.reason === "unsettled" && onLocalUnsettledProbe(generation, probeSnapshot)) return;
  closeSessionMutationGate(sessionId);
  await waitForSessionMutationGateCloseEffects(sessionId);
  onFinish(generation);
};
