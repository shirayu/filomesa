/**
 * Carries keyboard/mouse focus across the remount that a branch switch causes.
 *
 * Switching to a sibling branch remounts the message list viewport, which
 * destroys the previous/next button that was just pressed. The message header
 * is only revealed on hover or focus-within, so losing both hides the header
 * and the user cannot press the button again without moving the mouse. The
 * header at the same message position claims this handoff on mount and
 * refocuses the same direction button.
 */
export type BranchNavigationDirection = "previous" | "next";

type PendingHandoff = {
  position: number;
  direction: BranchNavigationDirection;
  requestedAt: number;
};

/** Handoffs older than this are stale (e.g. the target never mounted). */
const HANDOFF_TTL_MS = 2000;

let pending: PendingHandoff | null = null;

export const requestBranchNavigationFocusHandoff = (position: number, direction: BranchNavigationDirection): void => {
  pending = { position, direction, requestedAt: Date.now() };
};

/** Returns and clears the handoff when it targets `position` and is still fresh. */
export const claimBranchNavigationFocusHandoff = (position: number): BranchNavigationDirection | null => {
  const current = pending;
  if (current === null || current.position !== position) {
    return null;
  }
  pending = null;
  return Date.now() - current.requestedAt <= HANDOFF_TTL_MS ? current.direction : null;
};

export const resetBranchNavigationFocusHandoff = (): void => {
  pending = null;
};
