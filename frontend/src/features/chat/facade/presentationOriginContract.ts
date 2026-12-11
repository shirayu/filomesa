/**
 * Origin classifier: separates "why did we fetch" (trigger) from "what caused this settled
 * snapshot's data to change" (origin). This module is the sole production consumer of the
 * tab-local action ledger and the backend's owner-scoped `action_settlement` cause for origin
 * purposes; it must never read `terminal_result` content, selected message, action timestamps,
 * cross-tab hint presence/absence, or sourceTab identity as origin evidence. Keeping those
 * signals separate prevents transport details and incidental snapshot content from becoming
 * causality evidence.
 *
 * Origin is presentation-only causality: it must never be wired into canonical identity equality,
 * clock ordering, or mutation-gate close/reopen decisions. Freshness and safety are decided
 * elsewhere (`remotePresentationApply.ts`, `useChatPendingRemotePresentation.ts`).
 */

import { hasMatchingLocalAction } from "@/features/chat/sessions/chatLocalActionLedger";
import { PRESENTATION_ORIGIN_KIND, type PresentationOriginKind } from "@/types/api/contracts.gen";
import type { RuntimeHistoryActionSettlement } from "@/types/api/types.gen";
import type { SessionId } from "@/types/semantic-types.gen";

export type { PresentationOriginKind };

export interface ClassifyPresentationOriginParams {
  readonly sessionId: SessionId;
  /** The backend owner-scoped action cause carried by this settled snapshot, or absent. */
  readonly actionSettlement: RuntimeHistoryActionSettlement | null | undefined;
  /**
   * Whether this is the first settled snapshot this tab has synced for the session (no prior
   * session sync mark). This is caller-supplied hydration state, not inferred from the ledger:
   * the ledger only proves local causation, it does not know whether this tab has synced this
   * session before. Defaults to false (not initial hydration) so callers that omit it get the
   * conservative `unknown` classification instead of a false `initial`.
   */
  readonly isInitialHydration?: boolean;
}

/**
 * `matching local proof > initial > unknown`, in that precedence order:
 * - A backend cause that matches this tab's local ledger entry (same session, same action ID and
 *   kind) is `local-proven`.
 * - Otherwise, if the caller marks this as the tab's first settled snapshot for the session, it is
 *   `initial` -- there is no prior visible state this could be "updating".
 * - Everything else -- cause absent, or a cause that does not match the local ledger (stale,
 *   wrong-session, wrong-generation/kind, or simply another tab's action) -- is `unknown`. It is
 *   never inferred to be a remote update: absence of local proof is not proof of remote origin.
 */
export const classifyPresentationOrigin = (params: ClassifyPresentationOriginParams): PresentationOriginKind => {
  const { sessionId, actionSettlement, isInitialHydration = false } = params;

  if (
    actionSettlement != null &&
    hasMatchingLocalAction(sessionId, {
      actionId: actionSettlement.action_id,
      actionKind: actionSettlement.action_kind,
    })
  ) {
    return PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN;
  }

  if (isInitialHydration) {
    return PRESENTATION_ORIGIN_KIND.INITIAL;
  }

  return PRESENTATION_ORIGIN_KIND.UNKNOWN;
};
