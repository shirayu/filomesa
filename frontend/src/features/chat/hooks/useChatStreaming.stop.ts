import type { QueryClient } from "@tanstack/react-query";
import { triggerChatHistoryReconciliation } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import {
  clearLocalActionOnDefinitiveFailure,
  markLocalActionAwaitingSettlement,
} from "@/features/chat/sessions/chatLocalActionLedger";
import type { ActionId, MessageId, SessionId } from "@/types/semantic-types.gen";
import type { PersistedMessageActionResult } from "./useChatPersistedActionOutcome";
import { stopSettlementToPersistedActionResult } from "./useChatStopPersistedActionOutcome";

/**
 * Stop-request state machine, kept distinct from the stream's own isLoading so a
 * failed stop/finalize API call cannot fall back to `Send` while the aborted
 * partial has not actually committed. See docs/frontend/architecture/chat/streaming.md.
 */
export type StopStreamState = "idle" | "stopping" | "stop-failed" | "stopped";

/**
 * Whether Send must stay hidden (Stop shown instead). "stop-failed" is included so the
 * user can retry the same Stop action instead of landing on a disabled Send with no
 * visible way to retry.
 */
export const isStopBusy = (stopState: StopStreamState): boolean =>
  stopState === "stopping" || stopState === "stop-failed";

export interface StopTarget {
  sessionId: SessionId;
  assistantMessageId: MessageId;
  actionId: ActionId;
}

const isSameStopTarget = (a: StopTarget | null, b: StopTarget | null): boolean =>
  a !== null &&
  b !== null &&
  a.sessionId === b.sessionId &&
  a.assistantMessageId === b.assistantMessageId &&
  a.actionId === b.actionId;

export interface RunStopMessageDeps {
  currentSessionId: SessionId | undefined;
  streamingMessageId: MessageId | null;
  streamingActionId: ActionId | null;
  /**
   * The target captured when a stop is first requested. While stopState is
   * "stop-failed", the underlying stream may have already unloaded (streamingMessageId
   * cleared to null by cleanup), so retrying Stop must keep targeting this pinned
   * identity rather than re-reading the live stream state.
   */
  pinnedStopTarget: StopTarget | null;
  /**
   * Reads the live pinned target at response time (not the value captured at call
   * start), so a stale stop response arriving after the session/target changed can
   * detect the mismatch and avoid overwriting the newer state. See
   * docs/frontend/architecture/chat/streaming.md.
   */
  getPinnedStopTarget: () => StopTarget | null;
  setStopState: (state: StopStreamState) => void;
  setPinnedStopTarget: (target: StopTarget | null) => void;
  stopStream: (sessionId: SessionId, assistantMessageId: MessageId, actionId: ActionId) => Promise<unknown>;
  abortLocalStream: () => void;
  onSessionGone: (sessionId: SessionId) => void;
  onStopError: (error: unknown) => void;
  onStopPersistedActionOutcome?: (outcome: PersistedMessageActionResult) => void;
  queryClient: QueryClient;
}

/**
 * Stop button handler: for a persisted, in-flight stream, waits for the backend
 * stop/finalize API to commit the partial before closing the local fetch. A failed
 * stop leaves stopState as "stop-failed" and does not touch the local fetch, since
 * it may still be delivering content the backend never persisted; onStopError surfaces
 * the failure through the same chat error UI as other persisted actions so the user
 * can see why Stop did not complete and knows retrying Stop is the recovery path.
 */
export const runStopMessage = async (deps: RunStopMessageDeps): Promise<void> => {
  const {
    currentSessionId,
    streamingMessageId,
    streamingActionId,
    pinnedStopTarget,
    getPinnedStopTarget,
    setStopState,
    setPinnedStopTarget,
    stopStream,
    abortLocalStream,
    onSessionGone,
    onStopError,
    onStopPersistedActionOutcome,
    queryClient,
  } = deps;
  const target =
    pinnedStopTarget ??
    (currentSessionId && streamingMessageId && streamingActionId
      ? { sessionId: currentSessionId, assistantMessageId: streamingMessageId, actionId: streamingActionId }
      : null);
  if (!target) {
    // No persisted stream to finalize (temp/unsaved chat, or nothing streaming):
    // aborting the local fetch is the entire contract.
    abortLocalStream();
    return;
  }
  setPinnedStopTarget(target);
  setStopState("stopping");
  // Stop must keep the ledger entry alive past local stream teardown (which clears unrelated
  // local-only stream state in useChatStreaming's finally block) until an accepted terminal
  // settlement or definitive failure is observed below.
  markLocalActionAwaitingSettlement(target.sessionId, target.actionId);
  try {
    const stopResult = await stopStream(target.sessionId, target.assistantMessageId, target.actionId);
    // The session/pinned target may have changed while this request was in flight
    // (e.g. the user switched sessions after a stop-failed retry); a stale response
    // must not resurrect state for a target that is no longer the active one.
    if (!isSameStopTarget(getPinnedStopTarget(), target)) return;
    if (isTerminalStopSettlement(stopResult)) {
      // Keep the local proof until the subsequent runtime-history snapshot is accepted by the
      // visible-history owner. The stop endpoint's response proves backend settlement, but it is
      // not itself the snapshot consumed by the presentation-origin classifier.
      onStopPersistedActionOutcome?.(stopSettlementToPersistedActionResult(stopResult));
    } else if (isStopPending(stopResult)) {
      setStopState("stop-failed");
      void triggerChatHistoryReconciliation(queryClient, target.sessionId, "stop-complete", {
        onPersistedActionOutcome: onStopPersistedActionOutcome,
      });
      return;
    } else if (isTerminalSessionDeleted(stopResult)) {
      clearLocalActionOnDefinitiveFailure(target.sessionId, target.actionId);
      onStopPersistedActionOutcome?.({ status: "failed" });
      onSessionGone(target.sessionId);
      return;
    } else {
      clearLocalActionOnDefinitiveFailure(target.sessionId, target.actionId);
      onStopPersistedActionOutcome?.({ status: "failed" });
    }
    setStopState("stopped");
    setPinnedStopTarget(null);
    abortLocalStream();
    // Fire-and-forget: the persisted partial is already committed backend-side (stopStream only
    // resolves after that commit), so this reconciliation refetch is UI convergence, not part of
    // the stop contract itself, and must not block Send from becoming available again.
    void triggerChatHistoryReconciliation(queryClient, target.sessionId, "stop-complete");
  } catch (error) {
    if (!isSameStopTarget(getPinnedStopTarget(), target)) return;
    setStopState("stop-failed");
    onStopError(error);
  }
};

const isTerminalStopSettlement = (
  value: unknown,
): value is Parameters<typeof stopSettlementToPersistedActionResult>[0] =>
  Boolean(value && typeof value === "object" && "status" in value && value.status === "terminal-complete");

const isStopPending = (value: unknown): boolean =>
  Boolean(value && typeof value === "object" && "status" in value && value.status === "stop-pending");

const isTerminalSessionDeleted = (value: unknown): boolean =>
  Boolean(value && typeof value === "object" && "status" in value && value.status === "terminal-session-deleted");
