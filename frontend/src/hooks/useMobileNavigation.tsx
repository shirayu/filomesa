import { createContext, type ReactNode, useCallback, useContext, useRef } from "react";

interface MobileNavigationContextValue {
  registerOpen: (open: () => void) => void;
  openNavigation: () => void;
}

const MobileNavigationContext = createContext<MobileNavigationContextValue | null>(null);

export const MobileNavigationProvider = ({ children }: { children: ReactNode }) => {
  const openRef = useRef<(() => void) | null>(null);

  const registerOpen = useCallback((nextOpen: () => void) => {
    openRef.current = nextOpen;
  }, []);

  const openNavigation = useCallback(() => {
    openRef.current?.();
  }, []);

  return (
    <MobileNavigationContext.Provider value={{ registerOpen, openNavigation }}>
      {children}
    </MobileNavigationContext.Provider>
  );
};

export const useMobileNavigation = () => {
  const context = useContext(MobileNavigationContext);
  if (!context) {
    throw new Error("useMobileNavigation must be used within MobileNavigationProvider");
  }
  return context;
};
