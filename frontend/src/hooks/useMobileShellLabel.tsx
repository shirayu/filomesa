import { createContext, type ReactNode, useContext, useEffect, useMemo, useState } from "react";

interface MobileShellLabelContextValue {
  overrideLabel: string | undefined;
  setOverrideLabel: (label: string | undefined) => void;
}

const MobileShellLabelContext = createContext<MobileShellLabelContextValue | null>(null);

export const MobileShellLabelProvider = ({ children }: { children: ReactNode }) => {
  const [overrideLabel, setOverrideLabel] = useState<string | undefined>(undefined);

  const value = useMemo(() => ({ overrideLabel, setOverrideLabel }), [overrideLabel]);

  return <MobileShellLabelContext.Provider value={value}>{children}</MobileShellLabelContext.Provider>;
};

export const useMobileShellLabelValue = () => useContext(MobileShellLabelContext)?.overrideLabel;

/**
 * Lets a page override the mobile shell header label with dynamic content
 * (e.g. the active chat session's title) instead of the static route label.
 * The override is cleared on unmount so navigating away restores the route default.
 * No-ops outside MobileShellLabelProvider so pages can be unit-tested without the app shell.
 */
export const useMobileShellLabel = (label: string | undefined) => {
  const context = useContext(MobileShellLabelContext);
  const setOverrideLabel = context?.setOverrideLabel;

  useEffect(() => {
    setOverrideLabel?.(label);
    return () => setOverrideLabel?.(undefined);
  }, [label, setOverrideLabel]);
};
