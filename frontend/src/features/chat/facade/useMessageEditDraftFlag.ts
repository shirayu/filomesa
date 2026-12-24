import { useCallback, useRef } from "react";

/** Tracks whether a message edit draft is open, for the history sync that must not overwrite it. */
export const useMessageEditDraftFlag = () => {
  const hasMessageEditDraftRef = useRef(false);
  const onMessageEditDraftStateChange = useCallback((hasMessageEditDraft: boolean) => {
    hasMessageEditDraftRef.current = hasMessageEditDraft;
  }, []);
  return { hasMessageEditDraftRef, onMessageEditDraftStateChange };
};
