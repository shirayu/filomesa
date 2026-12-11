import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import type { SessionId } from "@/types/semantic-types.gen";
import type { RuntimeHistoryApplyContext } from "./runtimeHistoryApplyOwner";
import type { ReconciliationOutcome } from "./runtimeReconciliationAttempt";
import type { ReconciliationAckResult } from "./runtimeReconciliationFacade.ack";

export type ReconciliationTriggerReason =
  | "route"
  | "reconnect"
  | "visible"
  | "event"
  | "mutation-completion"
  | "probe"
  | "stop-complete"
  | "local-stream";

/** Closed lifecycle vocabulary spanning transport and visible apply owners. */
export type ReconciliationEpisodeState =
  | "idle"
  | "fetching"
  | "settled-observed"
  | "applying"
  | "pending-presentation"
  | "applied"
  | "terminal-handoff";

export interface RuntimeReconciliationFacadeOptions {
  apply: (
    payload: RuntimeHistorySettledResponse,
    context: RuntimeHistoryApplyContext,
  ) => ReconciliationAckResult | Promise<ReconciliationAckResult>;
  onOutcome?: (outcome: ReconciliationOutcome) => void;
  fetch?: (sessionId: SessionId, signal?: AbortSignal) => Promise<unknown>;
  sleep?: (delayMs: number) => Promise<void>;
  now?: () => number;
}
