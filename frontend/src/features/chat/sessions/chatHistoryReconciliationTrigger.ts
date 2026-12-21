import type { QueryClient, RefetchOptions } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";
import type { PersistedMessageActionResult } from "@/features/chat/hooks/useChatPersistedActionOutcome";
import type { SessionId } from "@/types/semantic-types.gen";
import type { ReconciliationTriggerReason } from "./runtimeReconciliationFacade";

/**
 * Callers outside the CHAT_HISTORY queryFn (Stop complete, explicit search navigation) that need the
 * facade to reconcile a session's history record the reason here, then force a refetch. useChatHistory's
 * queryFn consumes the reason for that one run and falls back to "event" for any other refetch cause
 * (cache invalidation from an unrelated mutation, React Query's own refetch-on-focus, etc).
 */
export interface PendingReconciliationTrigger {
  reason: ReconciliationTriggerReason;
  onPersistedActionOutcome?: (outcome: PersistedMessageActionResult) => void;
}

type PendingReconciliationEpisode = {
  reason: ReconciliationTriggerReason;
  callbacks: Array<(outcome: PersistedMessageActionResult) => void>;
};

type ReconciliationEpisodeIdentity = Readonly<{ owner: "chat-history-reconciliation" }>;

const pendingTriggers = new Map<SessionId, PendingReconciliationEpisode>();
const claimedEpisodes = new Map<
  ReconciliationEpisodeIdentity,
  { sessionId: SessionId; callbacks: Array<(outcome: PersistedMessageActionResult) => void> }
>();

const reportCallbackFailure = (error: unknown): void => {
  console.error("Chat reconciliation callback failed", error);
};

const settleCallbacks = (
  callbacks: Array<(outcome: PersistedMessageActionResult) => void>,
  outcome: PersistedMessageActionResult,
): void => {
  for (const callback of callbacks) {
    try {
      callback(outcome);
    } catch (error) {
      reportCallbackFailure(error);
    }
  }
};

/**
 * The useChatHistory queryFn claims one pending episode before starting its runtime query. The
 * returned settlement callback is the sole terminal owner: it detaches the claimed callbacks
 * before flushing them, so terminal settlement is idempotent and callback re-entry becomes the
 * next pending episode. Departure settles both pending and claimed episodes as aborted.
 */
const claimEpisode = (
  sessionId: SessionId,
  episode: PendingReconciliationEpisode,
): ((outcome: PersistedMessageActionResult) => void) | undefined => {
  if (episode.callbacks.length === 0) return undefined;
  const episodeIdentity: ReconciliationEpisodeIdentity = { owner: "chat-history-reconciliation" };
  claimedEpisodes.set(episodeIdentity, { sessionId, callbacks: episode.callbacks });
  return (outcome) => {
    const claimed = claimedEpisodes.get(episodeIdentity);
    if (!claimed) return;
    claimedEpisodes.delete(episodeIdentity);

    // A refetch can have claimed this episode before another caller registered its own episode.
    // Detach that already-pending episode before invoking callbacks so callback re-entry remains
    // deferred to a later episode while the in-flight refetch still settles the work it observed.
    const pending = pendingTriggers.get(sessionId);
    pendingTriggers.delete(sessionId);
    settleCallbacks(claimed.callbacks, outcome);
    if (pending) settleCallbacks(pending.callbacks, outcome);
  };
};

export const consumePendingReconciliationTrigger = (sessionId: SessionId): PendingReconciliationTrigger => {
  const trigger = pendingTriggers.get(sessionId);
  if (trigger === undefined) return { reason: "event" };
  pendingTriggers.delete(sessionId);
  return {
    reason: trigger.reason,
    onPersistedActionOutcome: claimEpisode(sessionId, trigger),
  };
};

const triggerChatHistoryReconciliationWithOptions = async (
  queryClient: QueryClient,
  sessionId: SessionId,
  reason: ReconciliationTriggerReason,
  options?: Pick<PendingReconciliationTrigger, "onPersistedActionOutcome">,
  refetchOptions?: RefetchOptions,
): Promise<void> => {
  const pending = pendingTriggers.get(sessionId) ?? { reason, callbacks: [] };
  pending.reason = reason;
  if (options?.onPersistedActionOutcome) pending.callbacks.push(options.onPersistedActionOutcome);
  pendingTriggers.set(sessionId, pending);
  const queryFilters = { queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) };
  if (refetchOptions === undefined) {
    await queryClient.refetchQueries(queryFilters);
  } else {
    await queryClient.refetchQueries(queryFilters, refetchOptions);
  }
};

export const triggerChatHistoryReconciliation = (
  queryClient: QueryClient,
  sessionId: SessionId,
  reason: ReconciliationTriggerReason,
  options?: Pick<PendingReconciliationTrigger, "onPersistedActionOutcome">,
): Promise<void> => triggerChatHistoryReconciliationWithOptions(queryClient, sessionId, reason, options);

/**
 * Visible recovery surfaces history query failures to its caller. `reason` lets a recovery that was
 * deferred behind a local stream keep its `local-stream` provenance without losing that contract.
 */
export const triggerVisibleChatHistoryReconciliation = (
  queryClient: QueryClient,
  sessionId: SessionId,
  reason: Extract<ReconciliationTriggerReason, "visible" | "local-stream"> = "visible",
): Promise<void> =>
  triggerChatHistoryReconciliationWithOptions(queryClient, sessionId, reason, undefined, { throwOnError: true });

export const removeChatHistoryCache = (queryClient: QueryClient, sessionId: SessionId): void => {
  const pending = pendingTriggers.get(sessionId);
  pendingTriggers.delete(sessionId);
  if (pending) settleCallbacks(pending.callbacks, { status: "aborted" });
  for (const [episodeIdentity, claimed] of claimedEpisodes) {
    if (claimed.sessionId !== sessionId) continue;
    claimedEpisodes.delete(episodeIdentity);
    settleCallbacks(claimed.callbacks, { status: "aborted" });
  }
  queryClient.removeQueries({ queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) });
};
