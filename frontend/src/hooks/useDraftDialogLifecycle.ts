import { useCallback, useEffect, useRef, useState } from "react";
import { useLatestRef } from "@/hooks/useLatestRef";

interface UseDraftDialogLifecycleOptions<TSessionKey> {
  open: boolean;
  sessionKey: TSessionKey;
  resetDraftFromSource: () => void;
  resetTransientState: () => void;
  onOpenChange: (open: boolean) => void;
  canClose?: () => boolean;
}

interface UseDraftDialogLifecycleResult {
  sessionVersion: number;
  isCurrentSession: (sessionVersion: number) => boolean;
  close: () => boolean;
}

export function useDraftDialogLifecycle<TSessionKey>({
  open,
  sessionKey,
  resetDraftFromSource,
  resetTransientState,
  onOpenChange,
  canClose,
}: UseDraftDialogLifecycleOptions<TSessionKey>): UseDraftDialogLifecycleResult {
  const [sessionVersion, setSessionVersion] = useState(0);
  const sessionVersionRef = useRef(0);
  const openRef = useRef(open);
  const sessionKeyRef = useRef(sessionKey);
  const initializedRef = useRef(false);
  const closeHandledRef = useRef(false);

  const resetDraftFromSourceRef = useLatestRef(resetDraftFromSource);
  const resetTransientStateRef = useLatestRef(resetTransientState);
  const onOpenChangeRef = useLatestRef(onOpenChange);
  const canCloseRef = useLatestRef(canClose);

  const resetSession = useCallback(() => {
    sessionVersionRef.current += 1;
    setSessionVersion(sessionVersionRef.current);
    resetDraftFromSourceRef.current();
    resetTransientStateRef.current();
  }, [resetDraftFromSourceRef, resetTransientStateRef]);

  useEffect(() => {
    const wasOpen = initializedRef.current ? openRef.current : false;
    const sessionChanged = !initializedRef.current || !Object.is(sessionKeyRef.current, sessionKey);

    if (open && (!wasOpen || sessionChanged)) {
      closeHandledRef.current = false;
      resetSession();
    } else if (!open && wasOpen && !closeHandledRef.current) {
      resetSession();
      closeHandledRef.current = true;
    }

    initializedRef.current = true;
    openRef.current = open;
    sessionKeyRef.current = sessionKey;
  }, [open, resetSession, sessionKey]);

  const isCurrentSession = useCallback((version: number) => sessionVersionRef.current === version, []);

  const close = useCallback(() => {
    if (canCloseRef.current && !canCloseRef.current()) {
      return false;
    }

    resetSession();
    closeHandledRef.current = true;
    onOpenChangeRef.current(false);
    return true;
  }, [resetSession, canCloseRef, onOpenChangeRef]);

  return { sessionVersion, isCurrentSession, close };
}
