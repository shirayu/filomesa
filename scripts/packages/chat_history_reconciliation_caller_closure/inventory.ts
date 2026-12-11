/**
 * Independently maintained expected set of direct accepted-apply callers for Task 01-04
 * (`tmp/chat-multitab-recovery/source-inventory.md`, rows A-01..A-05). This is the taskfiles-owned
 * oracle the checker compares a live repository scan against; it must never be regenerated from
 * that scan itself (CLAUDE.md: "Avoid self-validating checks").
 *
 * A row's `port` is the shared exact-acceptance port import
 * (`commitExactAcceptedApplyRevision` from `chatSaveCoordinator.ts`) that closure requires; a row's
 * `ownerProofNote` documents why a call site cannot route through that port when `port` is false,
 * per the task's "or carry a documented owner-specific proof" allowance.
 */
export interface CallerClosureRow {
  readonly id: string;
  readonly file: string;
  readonly consumer: string;
  readonly requiresExactAcceptancePort: true;
  readonly ownerProofNote?: string;
}

export const CALLER_CLOSURE_INVENTORY: readonly CallerClosureRow[] = [
  {
    id: "A-01",
    file: "frontend/src/features/chat/facade/remotePresentationApply.ts",
    consumer: "applyPendingRemotePresentation / commitAcceptedPresentation",
    requiresExactAcceptancePort: true,
  },
  {
    id: "A-02",
    file: "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.applyOwner.ts",
    consumer: "commitSettledHistoryForApplyOwner",
    requiresExactAcceptancePort: true,
  },
  {
    id: "A-03",
    file: "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.graphLoad.ts",
    consumer: "applyGraphHistoryLoad",
    requiresExactAcceptancePort: true,
  },
  {
    id: "A-04",
    file: "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.localCanonicalSync.ts",
    consumer: "commitLocalCanonicalHistoryPresentation",
    requiresExactAcceptancePort: true,
  },
  {
    id: "A-05",
    file: "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.titleOnlyEquivalence.ts",
    consumer: "commitTitleOnlyEquivalence",
    requiresExactAcceptancePort: true,
  },
];

/**
 * `chatSaveCoordinator.ts` itself defines the port and legitimately calls the underlying
 * `commitAcceptedApplyRevision` directly; it is the port's owner, not a caller of it, so it is
 * excluded from the closed caller inventory rather than added as a sixth row.
 */
export const PORT_OWNER_FILE = "frontend/src/features/chat/sessions/chatSaveCoordinator.ts";

/**
 * The render-driven (non-facade) history sync path is a second, pre-existing production entry
 * point into the same apply-owner call graph (`useChatPageEffects.sessionHistory.ts`), reached
 * through React Query cache updates rather than a live reconciliation episode. It does not call
 * `commitAcceptedApplyRevision` directly itself — it reaches the same five A-01..A-05 owners through
 * `applySettledHistory` — so it is not a sixth direct caller; it is recorded here so a future direct
 * commit added to this file is not silently treated as already covered by this note.
 */
export const RENDER_DRIVEN_SYNC_ENTRYPOINT_FILE =
  "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.ts";
