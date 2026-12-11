import { createContext, type ReactNode, useCallback, useContext, useRef } from "react";

interface MobileModelSelectContextValue {
  registerToggle: (toggle: () => void) => void;
  toggleModelSelect: () => void;
}

const MobileModelSelectContext = createContext<MobileModelSelectContextValue | null>(null);

export const MobileModelSelectProvider = ({ children }: { children: ReactNode }) => {
  const toggleRef = useRef<(() => void) | null>(null);
  const pendingToggleRef = useRef(false);

  const registerToggle = useCallback((newToggle: () => void) => {
    toggleRef.current = newToggle;
    if (pendingToggleRef.current) {
      pendingToggleRef.current = false;
      newToggle();
    }
  }, []);

  const toggleModelSelect = useCallback(() => {
    if (toggleRef.current) {
      toggleRef.current();
      return;
    }
    pendingToggleRef.current = !pendingToggleRef.current;
  }, []);

  return (
    <MobileModelSelectContext.Provider value={{ registerToggle, toggleModelSelect }}>
      {children}
    </MobileModelSelectContext.Provider>
  );
};

const noopMobileModelSelectContext: MobileModelSelectContextValue = {
  registerToggle: () => {},
  toggleModelSelect: () => {},
};

/**
 * No-ops outside MobileModelSelectProvider so callers like workflow parameter
 * panels (which reuse the model selector state hook outside the chat header)
 * don't need to special-case rendering context.
 */
export const useMobileModelSelect = () => useContext(MobileModelSelectContext) ?? noopMobileModelSelectContext;
