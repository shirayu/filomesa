import { createContext, type ReactNode, useCallback, useContext, useRef } from "react";

export type MobileParametersTab = "workflows" | "execution" | "debug-log" | "outline";

interface MobileParametersContextValue {
  registerToggle: (toggle: (tab?: MobileParametersTab) => void) => void;
  openParameters: (tab?: MobileParametersTab) => void;
}

const MobileParametersContext = createContext<MobileParametersContextValue | null>(null);

export const MobileParametersProvider = ({ children }: { children: ReactNode }) => {
  const toggleRef = useRef<((tab?: MobileParametersTab) => void) | null>(null);
  const pendingOpenRef = useRef<{ tab?: MobileParametersTab } | null>(null);

  const registerToggle = useCallback((newToggle: (tab?: MobileParametersTab) => void) => {
    toggleRef.current = newToggle;
    const pendingOpen = pendingOpenRef.current;
    pendingOpenRef.current = null;
    if (pendingOpen) {
      newToggle(pendingOpen.tab);
    }
  }, []);

  const openParameters = useCallback((tab?: MobileParametersTab) => {
    if (toggleRef.current) {
      toggleRef.current(tab);
      return;
    }
    pendingOpenRef.current = { tab };
  }, []);

  return (
    <MobileParametersContext.Provider value={{ registerToggle, openParameters }}>
      {children}
    </MobileParametersContext.Provider>
  );
};

export const useMobileParameters = () => {
  const context = useContext(MobileParametersContext);
  if (!context) {
    throw new Error("useMobileParameters must be used within MobileParametersProvider");
  }
  return context;
};
