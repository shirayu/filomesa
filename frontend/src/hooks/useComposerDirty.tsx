import { createContext, type ReactNode, useCallback, useContext, useMemo, useRef, useState } from "react";

export interface ComposerDirtyState {
  hasText: boolean;
  hasImages: boolean;
}

interface ComposerDirtyContextValue {
  dirty: ComposerDirtyState;
  setDirty: (state: ComposerDirtyState) => void;
  discardDraft: () => void;
  registerDraftDiscardHandler: (handler: () => void) => () => void;
}

const ComposerDirtyContext = createContext<ComposerDirtyContextValue | null>(null);

export const ComposerDirtyProvider = ({ children }: { children: ReactNode }) => {
  const [dirty, setDirty] = useState<ComposerDirtyState>({ hasText: false, hasImages: false });
  const handlerRef = useRef<(() => void) | null>(null);

  const registerDraftDiscardHandler = useCallback((handler: () => void) => {
    handlerRef.current = handler;
    return () => {
      if (handlerRef.current === handler) {
        handlerRef.current = null;
      }
    };
  }, []);

  const discardDraft = useCallback(() => {
    handlerRef.current?.();
  }, []);

  const value = useMemo(
    () => ({ dirty, setDirty, discardDraft, registerDraftDiscardHandler }),
    [dirty, discardDraft, registerDraftDiscardHandler],
  );

  return <ComposerDirtyContext.Provider value={value}>{children}</ComposerDirtyContext.Provider>;
};

export const useComposerDirty = () => {
  const context = useContext(ComposerDirtyContext);
  if (!context) {
    throw new Error("useComposerDirty must be used within ComposerDirtyProvider");
  }
  return context;
};
