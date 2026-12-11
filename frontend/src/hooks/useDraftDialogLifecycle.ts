import { useCallback, useEffect, useRef, useState } from "react";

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
  const resetDraftFromSourceRef = useRef(resetDraftFromSource);
  const resetTransientStateRef = useRef(resetTransientState);
  const onOpenChangeRef = useRef(onOpenChange);
  const canCloseRef = useRef(canClose);

  resetDraftFromSourceRef.current = resetDraftFromSource;
  resetTransientStateRef.current = resetTransientState;
  onOpenChangeRef.current = onOpenChange;
  canCloseRef.current = canClose;

  const resetSession = useCallback(() => {
    sessionVersionRef.current += 1;
    setSessionVersion(sessionVersionRef.current);
    resetDraftFromSourceRef.current();
    resetTransientStateRef.current();
  }, []);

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
  }, [resetSession]);

  return { sessionVersion, isCurrentSession, close };
}
