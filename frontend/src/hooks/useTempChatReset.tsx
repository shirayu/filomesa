import { createContext, useCallback, useContext, useMemo, useRef } from "react";

interface TempChatResetContextType {
  registerResetHandler: (handler: () => void) => () => void;
  triggerReset: () => void;
}

const TempChatResetContext = createContext<TempChatResetContextType | null>(null);

export const TempChatResetProvider = ({ children }: { children: React.ReactNode }) => {
  const resetHandlersRef = useRef<Set<() => void>>(new Set());

  const registerResetHandler = useCallback((handler: () => void) => {
    resetHandlersRef.current.add(handler);
    return () => {
      resetHandlersRef.current.delete(handler);
    };
  }, []);

  const triggerReset = useCallback(() => {
    for (const handler of resetHandlersRef.current) {
      handler();
    }
  }, []);

  const value = useMemo(() => ({ registerResetHandler, triggerReset }), [registerResetHandler, triggerReset]);

  return <TempChatResetContext.Provider value={value}>{children}</TempChatResetContext.Provider>;
};

export const useTempChatReset = () => {
  const context = useContext(TempChatResetContext);
  if (!context) {
    throw new Error("useTempChatReset must be used within TempChatResetProvider");
  }
  return context;
};
