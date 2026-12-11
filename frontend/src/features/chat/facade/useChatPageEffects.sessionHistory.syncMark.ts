import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";

export type SessionHistorySyncMarkChangeHandler = (mark: SessionHistorySyncMark | null) => void;

export const commitSessionHistorySyncMark = (
  lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null>,
  mark: SessionHistorySyncMark | null,
  onChange?: SessionHistorySyncMarkChangeHandler,
): void => {
  lastSyncedSessionKeyRef.current = mark;
  onChange?.(mark);
};
